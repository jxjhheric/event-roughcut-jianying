# event-roughcut-jianying

面向活动拍摄素材的自动快剪与剪映专业版（JianyingPro）建稿 Skill。根据活动流程文稿、本地视频素材与 BGM（或参考视频音轨），完成主题视觉锚点提取、素材质检与密帧核验、音乐卡点 EDL 编排，并直接生成可编辑的剪映专业版草稿。

## 核心特性

- **主题驱动选片**：先从活动名称和流程文稿拆解必现视觉锚点（主题横幅/牌匾、关键人物、核心动作、收尾定格），结合联系表初筛与密帧核验，避免漏人、遮挡与误判。
- **活动快剪叙事语法**：遵循“开篇定调 → 仪式/高潮推进 → 细节与反打呼吸 → 主题落点收尾”，避免同机位同景别连续堆叠。
- **音乐卡点与帧网格对齐**：使用 `librosa` 分析 BGM 的 BPM、拍点（beats）、重拍（downbeats）及能量段落，并将剪辑出入点对齐工程帧率网格，防止剪映时间线错帧或产生黑缝。
- **明文生成剪映草稿**：基于 `pyJianYingDraft` 直接生成全新剪映草稿，默认静音视频轨、自动继承主素材分辨率与帧率，同时生成可选的 `backup_video` 备选轨与 `chapter_markers` 章节参考轨，并支持 WSL 与 Windows 路径自动转换。

## 目录结构

```text
event-roughcut-jianying/
├── SKILL.md                        # Agent 执行工作流与剪辑规范
├── references/
│   └── edl_schema.md               # footage_index / beats / roughcut_edl 数据结构说明
└── scripts/
    ├── 01_ingest_footage.py        # 扫描素材元数据、过滤异常镜头并生成带时间戳联系表
    ├── 02_analyze_bgm.py           # 分析 BGM 节拍、重拍与能量段落（beats.json）
    ├── validate_edl.py             # 校验 roughcut_edl.json 边界、连续性与卡点偏差
    └── 03_build_jianying_draft.py  # 导出剪映专业版草稿（含主轨/备选轨/BGM/章节标识轨）
```

## 环境依赖

- **系统工具**：`ffmpeg`（建议同时安装 `ffprobe`；未检测到 `ffprobe` 时，`01_ingest_footage.py` 与 `validate_edl.py` 会自动回退到 `pymediainfo`）
- **Python 包**：

```bash
pip install pyJianYingDraft librosa numpy opencv-python-headless Pillow
```

> 如本机未安装 `ffprobe`，可额外安装 `pip install pymediainfo`。

## 安装为 Agent Skill

将本仓库克隆或复制到你的 Skills 目录（例如 `~/.agents/skills/event-roughcut-jianying`）：

```bash
git clone https://github.com/jxjhheric/event-roughcut-jianying.git ~/.agents/skills/event-roughcut-jianying
```

在支持 Skills 的对话工具中通过 `$event-roughcut-jianying` 调用，提供素材目录、活动流程、目标时长与 BGM 路径即可。

## 脚本流程概览

如需单独调试或手工执行各阶段脚本，可按以下顺序运行：

1. **素材扫描与联系表生成**

```bash
python scripts/01_ingest_footage.py \
  --footage-dir "<FOOTAGE_DIR>" \
  --out-dir "<WORK_DIR>" \
  --min-duration 1.5 \
  --frames-per-clip 6
```

2. **BGM 节拍与能量分析**

```bash
python scripts/02_analyze_bgm.py \
  --bgm "<BGM_PATH>" \
  --out "<WORK_DIR>/beats.json"
```

3. **编写并校验 EDL**（数据结构见 [`references/edl_schema.md`](references/edl_schema.md)）

```bash
python scripts/validate_edl.py \
  --edl "<WORK_DIR>/roughcut_edl.json" \
  --footage-index "<WORK_DIR>/footage_index.json" \
  --beats "<WORK_DIR>/beats.json"
```

4. **生成剪映专业版草稿**

```bash
python scripts/03_build_jianying_draft.py \
  --edl "<WORK_DIR>/roughcut_edl.json" \
  --drafts-dir "<JIANYING_DRAFTS_DIR>" \
  --overwrite
```

- 在 WSL 中运行且草稿给 Windows 版剪映使用时，默认 `--path-mode auto` 会自动将 `/mnt/<drive>/...` 转为 `<DRIVE>:\...`；在原生 Windows Python 下可使用 `--path-mode native`。
- 如果剪映列表未立即显示新草稿，重启剪映专业版或进入任意草稿后返回首页即可刷新。
