# 工程独立性与文件指纹

`gt_studio_headphones.blend` 是为 #23292 独立制作的耳机工程。结构特征包括双轴叉臂、17 条滑轨小刻度、每侧 456 个阵列微孔、独立的 40 mm 动圈组件及双端编织线。下列记录用于核对这一份工程与媒体的对应关系。

## 独立性声明与核对边界

权利人对最终批准并正式交付的版本声明，**100% 为 #23292 本单独立原创，与同系列其他订单零模板复用**。声明覆盖模型及场景、程序化材质、约束和动画、构建、核验与渲染脚本、媒体及文档。沿用本单历次修订的数据及未受影响的画面属于同一作品的版本延续。

本次技术核对限于本工程的原生结构、资源路径、脚本、媒体及其 SHA-256。未进行跨订单全库比对，文件指纹不能证明创作过程或权属。权利人须另核制作来源、同系列模板使用历史、第三方权利和授权资格，并最终批准交付提交及条款。声明与完整 AI 训练、内部评测分析、改写加工和反向拆题授权，均以[正式交付条款](LICENSE_AND_PROVENANCE.md)为准，随获批的公开仓库精确 commit SHA 正式交付而生效。当前工作副本不构成提前确认或授权。

## 结构复核

2026 年 12 月 26 日，Blender 4.5.18 LTS 运行 `scripts/verify_gt_headphones.py` 返回 0。场景有 338 个对象，其中 288 个为独立可见部件，使用 288 个独立数据块。五个集合的可见部件分别为头梁滑轨 44、铰链叉臂 72、耳罩声学 102、耳垫控制 42、线缆附件 28。场景保留 554 个活动修改器、4 组共 8 个机械约束及 17 种程序化 PBR 表面。求值后含曲线的几何总量为 602963 个顶点、587636 个面。

工程内的 `Build source SHA256` 保留首次生成 v002 时的脚本记录。此后构建脚本加入未压缩保存、浏览器字段清理和防折环局部 X 轴偏移修正。本次直接在 v002 工程内更正两个防折环阵列并清理界面路径，保留原生修改器和动画。下表为当前文件的 SHA-256，复建时 Blender 内部地址等数据可能变化，结构等价性以断言复核。这些文件指纹不能替代正式交付的 Git commit SHA。

| 文件 | SHA-256 |
| --- | --- |
| `gt_studio_headphones.blend` | `37006657441e439a790ae3355751274495064d60472d903c867d610589da424b` |
| `previews/01_hero_three_quarter.png` | `51808c9ec4fe4b637018ba12d1fb3ef3ebaafb4f919aab7a9bd284c8a42c84e7` |
| `previews/02_driver_cutaway_or_detail.png` | `209f803d8a92d2637d3e03212b4a48369c2e57d3405165295847f51b2e25c46d` |
| `previews/03_fold_hinge_detail.png` | `6b36be7233e87ff7475bebf0740793855e3542265a596ba11f972621d05293b1` |
| `previews/04_controls_cable_rear.png` | `5ca8bc0ce7a9b772e82d15b27bfad961e9120769f2c771198cfa4293edc63bc4` |
| `previews/headphones_demo.mp4` | `8ef69834624ecd5c97da3a764b6fc67fa8576109a2a7510fa1ae58ba2bb5879f` |
| `previews/six_view_audit.png` | `594042c14dd3544b3844705da61031088d0e095659722df99265cced35f151c8` |

上表中 `01_hero_three_quarter.png`、`04_controls_cable_rear.png`（左右两半）、`six_view_audit.png` 及完整 120 帧 `headphones_demo.mp4` 均已由修正后的工程 `37006657441e439a790ae3355751274495064d60472d903c867d610589da424b` 重新渲染并替换落位。图 `02_driver_cutaway_or_detail.png` 在渲染时隔离了整条线缆，图 `03_fold_hinge_detail.png` 的画幅不包含两个插头，均沿用同一作品前版工程 `e5c6e2c88c43def28f97884bb9dce642ea6bfae6d5ee425199be6d1d9293614c` 的未受影响画面。新版视频经 `ffprobe` 实读为 H.264 High、1920×1080、`yuv420p`、24 fps、120 帧、5.000 秒、仅视频流、`+faststart`。
