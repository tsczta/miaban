"""讀 GLB 模型檔（glTF 2.0 的二進位格式）：頂點、三角形、貼圖座標、骨架、權重。

GLB 檔的結構：
    檔頭 12 個位元組：b"glTF"、版本、整個檔案的長度
    之後是一段一段的資料（chunk），每段開頭是 長度 + 種類：
      JSON 段：一份 JSON，描述場景裡有哪些節點、網格、材質、骨架，
               以及每一種資料放在二進位段的哪個位置
      BIN  段：真正的數字（座標、編號、權重）和圖片，全部接在一起

JSON 裡找資料要經過三層：
    accessor（這筆資料是什麼型別、有幾個）→ bufferView（在 BIN 段的第幾個位元組開始）→ BIN 段

骨架（skin）：
    每個關節是一個節點（node），節點有自己相對上一層的變換矩陣。
    每個頂點記錄它跟著哪 4 個關節動（JOINTS_0）和各自的權重（WEIGHTS_0）。
    這裡把它整理成 skeleton.py 用的格式：關節的位置、上一層關節、每個頂點對每個關節的權重。

只用到 struct、json、numpy，不需要其他 3D 套件。
"""
import json
import struct
from pathlib import Path

import numpy as np

# accessor 的 componentType 代號 → numpy 的型別
COMPONENT_TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16,
                   5125: np.uint32, 5126: np.float32}
# accessor 的 type → 每一筆有幾個數字
TYPE_SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_glb(path):
    """讀檔，回傳 (JSON 內容, BIN 段的位元組)。"""
    data = Path(path).read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)      # < 表示小端序，4s 是 4 個字元，I 是 4 位元組整數
    if magic != b"glTF" or version != 2:
        raise ValueError(f"{Path(path).name} 不是 glTF 2.0 的 GLB 檔")
    gltf, binary = None, b""
    offset = 12
    while offset < min(length, len(data)):
        size, kind = struct.unpack_from("<I4s", data, offset)
        body = data[offset + 8:offset + 8 + size]
        if kind == b"JSON":
            gltf = json.loads(body.decode("utf-8"))
        elif kind == b"BIN\x00":
            binary = body
        offset += 8 + size
    if gltf is None:
        raise ValueError(f"{Path(path).name} 裡沒有 JSON 段")
    return gltf, binary


def read_accessor(gltf: dict, binary: bytes, index: int) -> np.ndarray:
    """把一個 accessor 指到的資料讀成 numpy 陣列，形狀是 (幾筆, 每筆幾個數字)。"""
    accessor = gltf["accessors"][index]
    view = gltf["bufferViews"][accessor["bufferView"]]
    dtype = np.dtype(COMPONENT_TYPES[accessor["componentType"]])
    size = TYPE_SIZES[accessor["type"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", 0)
    count = accessor["count"]
    if stride and stride != dtype.itemsize * size:
        # 資料和別的資料交錯存放：每隔 stride 個位元組才是下一筆
        rows = [np.frombuffer(binary, dtype, size, start + i * stride) for i in range(count)]
        return np.array(rows)
    return np.frombuffer(binary, dtype, count * size, start).reshape(count, size).copy()


def read_image(gltf: dict, binary: bytes, index: int) -> bytes:
    """取出第 index 張圖片的原始位元組（JPEG 或 PNG 檔的內容）。"""
    view = gltf["bufferViews"][gltf["images"][index]["bufferView"]]
    start = view.get("byteOffset", 0)
    return binary[start:start + view["byteLength"]]


def _local_matrix(node: dict) -> np.ndarray:
    """節點相對上一層的 4×4 變換矩陣。檔案裡可能直接給矩陣，或分開給 位移、旋轉、縮放。"""
    if "matrix" in node:
        return np.array(node["matrix"], dtype=float).reshape(4, 4).T      # 檔案裡是一行一行存的，要轉置
    matrix = np.eye(4)
    if "rotation" in node:                                                # 四元數 (x, y, z, w) → 旋轉矩陣
        x, y, z, w = node["rotation"]
        matrix[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    matrix[:3, :3] = matrix[:3, :3] * np.array(node.get("scale", (1, 1, 1)))
    matrix[:3, 3] = node.get("translation", (0, 0, 0))
    return matrix


def world_matrices(gltf: dict):
    """每個節點在世界中的變換矩陣，以及每個節點的上一層是誰。"""
    nodes = gltf["nodes"]
    parent = {child: index for index, node in enumerate(nodes) for child in node.get("children", [])}
    world = {}

    def solve(index):
        if index not in world:
            local = _local_matrix(nodes[index])
            world[index] = solve(parent[index]) @ local if index in parent else local
        return world[index]

    for index in range(len(nodes)):
        solve(index)
    return world, parent


def load_glb(path) -> dict:
    """讀一個有骨架的 GLB 模型。回傳的字典：

    verts    靜止姿勢的頂點座標 (N, 3)，已經套用骨架和節點的變換
    faces    三角形 (M, 3)
    uvs      每個頂點的貼圖座標 (N, 2)，0–1；模型沒有貼圖座標時是 None
    image    顏色貼圖的檔案內容（bytes）；沒有貼圖時是 None
    vertex_colors  每個頂點的顏色 (N, 3)，0–255；模型沒有頂點顏色時是 None
    names、parents、rest   關節名稱、上一層關節的編號（最上層 -1，上一層一定排在前面）、靜止位置 (J, 3)
    weights  每個頂點對每個關節的權重 (N, J)
    """
    gltf, binary = read_glb(path)
    # 找出「有網格、也綁了骨架」的那個節點；找不到就說清楚是哪裡不對，不要讓程式莫名其妙當掉
    skinned = [node for node in gltf.get("nodes", []) if "mesh" in node and "skin" in node]
    if not skinned:
        raise ValueError(f"{path} 裡沒有綁骨架的模型。"
                         "從 Blender 匯出時，要把模型和骨架一起匯出（例如只剩預設方塊就是匯出錯場景）")
    node = skinned[0]
    primitive = gltf["meshes"][node["mesh"]]["primitives"][0]
    attributes = primitive["attributes"]
    positions = read_accessor(gltf, binary, attributes["POSITION"]).astype(float)
    if "indices" in primitive:
        faces = read_accessor(gltf, binary, primitive["indices"]).reshape(-1, 3).astype(int)
    else:                                                    # 沒有編號表：頂點每 3 個依序就是一個三角形
        faces = np.arange(len(positions)).reshape(-1, 3)
    uvs = None
    if "TEXCOORD_0" in attributes:
        uvs = read_accessor(gltf, binary, attributes["TEXCOORD_0"]).astype(float)
    vertex_colors = None
    if "COLOR_0" in attributes:
        raw = read_accessor(gltf, binary, attributes["COLOR_0"])
        # 顏色可能存成 0–1 的小數，或是 0–255、0–65535 的整數；一律換成 0–255，只留紅綠藍
        top = 1.0 if raw.dtype.kind == "f" else float(np.iinfo(raw.dtype).max)
        vertex_colors = raw[:, :3].astype(float) / top * 255.0
    joint_ids = read_accessor(gltf, binary, attributes["JOINTS_0"]).astype(int)
    joint_weights = read_accessor(gltf, binary, attributes["WEIGHTS_0"]).astype(float)

    skin = gltf["skins"][node["skin"]]
    joints = skin["joints"]                                  # 關節對應的節點編號
    inverse_bind = read_accessor(gltf, binary, skin["inverseBindMatrices"]).astype(float)
    inverse_bind = inverse_bind.reshape(-1, 4, 4).transpose(0, 2, 1)
    world, parent = world_matrices(gltf)

    # 靜止姿勢：每個頂點 = Σ 權重 × (關節的世界矩陣 × 反綁定矩陣) × 原始座標
    weights = np.zeros((len(positions), len(joints)))
    for column in range(4):
        np.add.at(weights, (np.arange(len(positions)), joint_ids[:, column]), joint_weights[:, column])
    weights /= weights.sum(axis=1, keepdims=True)
    homogeneous = np.hstack([positions, np.ones((len(positions), 1))])      # 補一個 1 才能乘 4×4 矩陣
    verts = np.zeros((len(positions), 3))
    for j, joint_node in enumerate(joints):
        matrix = world[joint_node] @ inverse_bind[j]
        verts += weights[:, j:j + 1] * (homogeneous @ matrix.T)[:, :3]

    # 關節：往上找最近的、也是關節的節點當作上一層；再排成「上一層在前面」的順序
    def joint_parent(joint_node):
        current = parent.get(joint_node)
        while current is not None and current not in joints:
            current = parent.get(current)
        return current

    order, placed = [], set()
    while len(order) < len(joints):
        for joint_node in joints:
            above = joint_parent(joint_node)
            if joint_node not in placed and (above is None or above in placed):
                order.append(joint_node)
                placed.add(joint_node)
    columns = [joints.index(joint_node) for joint_node in order]

    image = None
    material = gltf["materials"][primitive["material"]] if "material" in primitive else {}
    texture = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
    if texture is not None:
        image = read_image(gltf, binary, gltf["textures"][texture["index"]]["source"])
    return {
        "verts": verts, "faces": faces, "uvs": uvs, "image": image, "vertex_colors": vertex_colors,
        "names": [gltf["nodes"][n].get("name", f"joint_{n}") for n in order],
        "parents": [-1 if joint_parent(n) is None else order.index(joint_parent(n)) for n in order],
        "rest": np.array([world[n][:3, 3] for n in order]),
        "weights": weights[:, columns],
    }
