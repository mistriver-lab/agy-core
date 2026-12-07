"""
单元测试：ClientInspector 宿主环境探测与 asar 解析 (SPEC-36)
"""
import json
import struct
from pathlib import Path
from agy_builder.client_inspector import ClientInspector

def test_client_inspector_asar_version_parsing(monkeypatch, tmp_path):
    """断言 ClientInspector 能准确按 asar 二进制协议提取 package.json 中的版本号"""
    asar_fake = tmp_path / "app.asar"
    
    pkg_content = json.dumps({"name": "antigravity", "version": "2.31.2"}).encode("utf-8")
    header_dict = {
        "files": {
            "package.json": {
                "offset": "0",
                "size": len(pkg_content)
            }
        }
    }
    header_json_bytes = json.dumps(header_dict).encode("utf-8")
    json_size = len(header_json_bytes)
    # asar 协议规范:
    # 前 8 字节: 4 (uint32), header_size (uint32)
    # 后续 8 字节: dummy (uint32), json_size (uint32)
    # 之后是 json_bytes
    # 因此 payload 紧随 json_bytes 之后，起始绝对偏移为 16 + json_size
    # 满足 payload_base = 8 + header_size，则 header_size = 8 + json_size
    header_size = 8 + json_size
    header_bytes = struct.pack("<IIII", 4, header_size, header_size - 4, json_size)
    
    payload = header_bytes + header_json_bytes + pkg_content
    asar_fake.write_bytes(payload)
    
    # 优先让 asar_fake 替换掉检测路径
    monkeypatch.setattr(
        "os.path.expandvars",
        lambda p: str(asar_fake) if "app.asar" in p else p
    )
    
    ver = ClientInspector._read_client_version()
    assert ver == "v2.31.2", f"版本提取异常，期望 v2.31.2，实际得到: {ver}"
