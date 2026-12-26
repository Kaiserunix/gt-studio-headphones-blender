# 耳机结构与可执行评测

打开 `gt_studio_headphones.blend`，在副本上操作。左右以从 −Y 方向观察整机为准。控制对象使用局部坐标，长度以 mm 表示。第 1 帧呈现插接状态，第 19 帧插头退出 35 mm，第 34 帧滑轨完全伸出，第 45 帧收回，第 70 帧耳罩水平翻转完成。左右折叠分别在第 103 和 111 帧到位，保持至第 120 帧。

## T01 双轴铰链与折叠限位

在 `L | Fold` 和 `R | Fold` 的局部 Y 轴建立 0 至 95° 转动限位。在两侧 `Swivel` 的局部 Z 轴建立 0 至 90° 限位。依次输入上限的 −25%、50% 和 120%，测量求值后的局部矩阵。检查轴销和套筒径向间隙在 0.04 至 0.30 mm 之间，轴向啮合超过 0.8 mm。动画实际折叠为左 84°、右 26°。各轴独立限位，不能据此推定任意组合都无碰撞。

## T02 头梁刻度与伸缩联动

在左右 `Extension` 上限制局部 Z 位移为 0 至 32 mm。两组刻度都直接附在 `Slider carriage` 上。小刻度 17 条，大刻度 5 条，阵列常量偏移分别为 (0, 0, 2) 和 (0, 0, 8) mm。以滑座为基准，按求值网格连通性分离刻度并验证各相邻中心的三轴位移。沿滑轨检查头梁外皮、内衬、导套、饰线与导向嵌件的布尔槽，要求槽内射线贯通、侧向射线命中对应实壁。可对照[第 34 帧铰链特写](previews/03_fold_hinge_detail.png)。

## T03 双腔微孔与程序化材质

在每侧 `Capsule` 下分别保留前腔、后腔、隔离垫、八圈微孔阵列和声学背衬。三件腔体组件共用局部 X 轴，沿椭圆垫圈四个方向取样，检查其与前、后腔的实际接合。以射线逐对检查孔中心与金属孔壁，再检查接口开孔和相邻实壁。微孔阵列有实际厚度。沿活动材质输出找到 Principled BSDF，分别从 Roughness 和 Normal 沿有效连线反查 Wave Texture，法线经 Bump 的 Height 输入。参照[整机](previews/01_hero_three_quarter.png)、[六面检视](previews/six_view_audit.png)与[控制细节](previews/04_controls_cable_rear.png)。

## T04 内部 40 mm 动圈单元

在局部视图中，按防尘网、振膜、音圈、磁体、极板、声学背衬的轴向次序装配。两个径向方向都要满足 40 ± 0.25 mm 的振膜直径。极柱与音圈、音圈与磁体径向间隙均应大于 0.1 mm 且小于 1 mm，并存在轴向重叠。[动圈分解图](previews/02_driver_cutaway_or_detail.png)为展示拉开了间距，尺寸应在原工程中测量。

## 复核入口

在根目录运行单项测试。每条都须返回 0，打印对应任务通过记录和完成提示。默认全项及 `--check-kinematics` 另测双端防折环。各项断言见 `scripts/verify_gt_headphones.py`。整段运动可对照已使用修正后工程重新渲染的 [120 帧预览](previews/headphones_demo.mp4)。

```powershell
blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 gt_studio_headphones.blend --python scripts/verify_gt_headphones.py -- --check-task T01
if ($LASTEXITCODE -ne 0) { throw "T01 验收失败" }
blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 gt_studio_headphones.blend --python scripts/verify_gt_headphones.py -- --check-task T02
if ($LASTEXITCODE -ne 0) { throw "T02 验收失败" }
blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 gt_studio_headphones.blend --python scripts/verify_gt_headphones.py -- --check-task T03
if ($LASTEXITCODE -ne 0) { throw "T03 验收失败" }
blender.exe -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 gt_studio_headphones.blend --python scripts/verify_gt_headphones.py -- --check-task T04
if ($LASTEXITCODE -ne 0) { throw "T04 验收失败" }
```

## 2026 年 12 月 26 日实测

| 任务 | 两侧求值结果 | 退出码 |
| --- | --- | --- |
| T01 | 折叠 0、47.5、95°，水平翻转 0、45、90°。两轴径向间隙 0.150 和 0.140 mm | 0 |
| T02 | 位移 0、16、32 mm，17 条小刻度步距 2 mm，5 条大刻度步距 8 mm。每侧 45 条槽内射线贯通、9 条命中槽壁 | 0 |
| T03 | 每侧 456 对孔与孔壁射线检查，服务端口连通。隔离垫前后最小接合量 0.51、0.14 mm，两条材质支路各可追溯至两个波纹节点 | 0 |
| T04 | 振膜直径 40.046 mm，音圈内、外径向间隙为 0.51 和 0.80 mm | 0 |

双端防折环的四个中心在各自插头父坐标系的 Z 轴上，位置为 −17.00、−18.66、−20.32、−21.98 mm。对每端 6 对环面作三角形相交检查，两端均无相交。第 1、12、19、34 帧另测环面与自身尾套以外的可见部件，均未发现表面相交。

默认校验还遍历了 120 帧。耳罩之间的投影间隙下界最小值为 5.4387 mm，出现在第 111 帧。第 19 帧起，线与耳罩的投影间隙下界最小值为 4.7012 mm，出现在第 34 帧。这些距离只覆盖指定对象组及采样帧。
