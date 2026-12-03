from pathlib import Path

# 项目根目录（core/ 的上一级），供 Backend 虚拟根目录、持久化路径等共用
ROOT_DIR = Path(__file__).resolve().parent.parent

# 技能资产目录（SkillsMiddleware 的 sources 对应的真实路径）
SKILLS_DIR = ROOT_DIR / ".agents" / "skills"
