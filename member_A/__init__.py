"""让根目录的 A 模块沿用原有的 member_A.* 导入路径，兼容任意仓库目录名。"""
from pathlib import Path

__path__.append(str(Path(__file__).resolve().parent.parent))
