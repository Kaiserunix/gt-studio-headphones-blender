# GT Studio Headphones

在 Blender 4.5.18 LTS 中打开 `gt_studio_headphones.blend`，按空格播放第 1 至 120 帧，或在文本编辑器中查看 `START HERE | Assembly guide`。这副可折叠监听耳机采用公制尺度，1 BU = 1 m。场景保留 v002 的可编辑部件、材质节点、机械限位和关键帧。

![耳机三分之四视图](previews/01_hero_three_quarter.png)

## 静帧与动画

**预览版本说明**　当前工程已将双端防折环修正为沿插头轴线排列的四圈；受影响的图 01、图 04（左右两半）、六面检视和完整 120 帧动画均已使用修正后工程重新渲染落位。图 02 隔离了线缆、图 03 取景不包含两插头，按原图沿用（来源指纹详见 [UNIQUENESS_MANIFEST.md](UNIQUENESS_MANIFEST.md)）。

| 文件 | 内容 |
| --- | --- |
| [整机](previews/01_hero_three_quarter.png) | 头梁、外壳、耳垫与连接线 |
| [动圈分解](previews/02_driver_cutaway_or_detail.png) | 右耳罩的振膜、悬挂、音圈、支架与磁路沿轴向分开展示 |
| [铰链和滑轨](previews/03_fold_hinge_detail.png) | 伸至 32 mm 时的刻度、止挡和转轴 |
| [接口与控制](previews/04_controls_cable_rear.png) | 左侧 ANC 开关、指示灯和线缆，右侧音量旋钮和 USB-C |
| [六面检视](previews/six_view_audit.png) | 第 1 帧的前、右、后、左、顶、底六个等比例正交视角 |
| [播放动画](previews/headphones_demo.mp4) | 依次展示拔线、伸缩、耳罩水平旋转和双侧折叠 |

动圈分解、局部隔离和运镜只存在于后台渲染会话。原工程使用独立控制对象、约束和 F-Curve，无骨骼、流体模拟或几何节点修改器。线缆随插头刚性移动。运动范围和拆题方法见[评测说明](GT_SPEC_AND_TASKS.md)。

## 验证与复现

在工程根目录运行以下命令。默认检查资源、编辑结构、复杂度、运动学及交付隐私。第二条单独复验隐私。逐条读取进程退出码，要求为 0，并核对每项通过记录与末行完成提示 `Local checks complete. Human review pending.`。导入、加载、版本或断言报错均应停止验收。

```powershell
blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 gt_studio_headphones.blend --python scripts/verify_gt_headphones.py
if ($LASTEXITCODE -ne 0) { throw "全项验收失败" }
blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 gt_studio_headphones.blend --python scripts/verify_gt_headphones.py -- --check-privacy
if ($LASTEXITCODE -ne 0) { throw "隐私检查失败" }
```

- `scripts/build_gt_headphones.py` 从空白后台会话重建工程。复建时使用 `--out work/rebuild/gt_studio_headphones.blend` 留存独立副本。
- `scripts/render_6views.py` 生成六张正交图、拼图和带边界与哈希的 `views.json`。
- `scripts/render_final_media.py` 的 `--mode stills` 和 `--mode movie` 分别生成静帧与 24 fps 图像序列。`--mode stills --affected-only` 只生成图 01 和图 04，图 04 包含第 1、12 帧两半。为 `--out` 指定工程内尚未创建的工作目录。默认使用 OptiX，也支持 `--device CPU`。
- `scripts/png_privacy.py` 校验 PNG 块和 CRC 并移除文本。 `scripts/blend_ui.py` 根据文件结构检查浏览器缓存。 `scripts/privacy_audit.py` 扫描交付文件，要求工程采用未压缩的 Blender 4.5 格式。
- [来源和授权范围](LICENSE_AND_PROVENANCE.md)及[独立性与文件指纹](UNIQUENESS_MANIFEST.md)记录工程与预览的关系。

## 2026 年 12 月 26 日复核记录

Blender 4.5.18 LTS、Python 3.11.15、NumPy 1.26.4 下的默认校验返回 0。全部 18 个检查文件（含 5 张 PNG 文本块为 0、1 个 MP4 无主机元数据且 `moov_before_mdat`）均未检出本机绝对路径或用户名，保存的浏览器字段和打开后的文件浏览空间均无路径残留。下表记录正式交付媒体的实测技术规格。

| 媒体 | 实测规格 |
| --- | --- |
| 四张高清图 | 每张 1920×1080，Cycles OptiX，48 采样 |
| 六面检视 | 2880×1920，六张 960×960 原图，32 采样，最小边距 56 像素 |
| MP4 | 1920×1080，20 采样，H.264 High，`yuv420p`，24 fps，120 帧，5 秒，快启 |

三组渲染均启用 OpenImageDenoise。使用 FFmpeg 9.0.2 编码，以下命令以 ffprobe 9.0.2 实读视频，返回 0。

```powershell
ffprobe -v error -count_frames -show_streams -show_format -of json previews/headphones_demo.mp4
```
