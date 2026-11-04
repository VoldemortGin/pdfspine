# pdfspine 阅读顺序：根因与根治方案

诊断日期 2026-09-03 · 代码基线 `75a1ace`（v0.6.1）；仓库 HEAD 已前进到 `db8bfe9`（**仅 `conformance/` 下的分数刷新，无代码改动**，故本文结论不受影响）· 本文只做设计，未改任何实现代码

---

## 0. 一句话

`b6c027a`（2026-08-03，*fix(compat): align page order and text extraction with PyMuPDF*）在一次
13 文件 `+1786/−243` 的大杂烩提交里，把块排序从**几何序**静默换成了 **content-stream 绘制序**：

```diff
- region_lines.sort_by(|a, b| a.bbox.y0.total_cmp(&b.bbox.y0));
+ region_lines.sort_by_key(|line| line.seq);
```

commit message 对此**只字未提**，也没有任何 before/after 指标。结果是：几何 XY-cut 仍然正确地切出了
栏区域，但这些区域之间的先后改由"谁先被画"决定。在"绘制序 ≠ 阅读序"的排版上（多内容流拼版、
翻转 CTM、右栏先画）直接产出错误的阅读顺序。

**这不是"我们不如 PyMuPDF"，而是一次有明确引入点的回归。**

---

## (a) 现状：几何序与绘制序在代码里的分布

### A1. 用几何序的路径

| 位置 | 内容 |
|---|---|
| `layout.rs:531` `group_lines` | glyph → line：基线聚类（`LINE_TOL_FRAC=0.5`），cluster 内按前进轴排序 |
| `layout.rs:854` `detect_page_gutters` | 页面级竖带检测（1pt 分箱占用直方图，`min_gap = max(0.4·typ_size, 2.0)`） |
| `layout.rs:998` `split_on_gutter` | 一条基线 run 按竖带切成每栏一段 |
| `layout.rs:1900` `cut_lines` | 递归 XY-cut，产出 region 列表 |
| `layout.rs:1990` `find_column_cut` | 列切口（`min_x_gut = max(1.2·typ_h, 0.03·region_w)`） |
| `layout.rs:2059` `column_gutter` | 扫描线覆盖山谷（`tol = max(⌊0.1·行数⌋, 1)`） |
| `layout.rs:2165` `widest_y_gutter` | 横带间隙（`REGION_BAND_GAP_FRAC = 1.3`） |
| `tables.rs:478` | 表格排序：**纯 `(y0, x0)`**，完全独立的平行管线 |
| `py-bindings/src/lib.rs:427` `sorted_plain_text` | `sort=True` 时按 `(y0, x0)` 重排 line |
| `py-bindings/src/lib.rs:516/527` | `sort=True` 时 blocks/words 按 `(y, x)` 重排 |

### A2. 用绘制序（`seq`）的路径 —— 冲突就在这里

`Line.seq` = 该行**最早绘制**的 glyph 索引；`Block.seq` = 块内最小 line seq（`make_text_block`, 2239）。

**冲突点 1 — `layout.rs:1600`（region *内部*）**

```rust
region_lines.sort_by_key(|line| line.seq);
let mut region_blocks = Vec::new();
group_region_paragraphs(region_lines, &mut region_blocks);
```

作用：决定**同一个 region 内行的先后**，进而喂给 `group_region_paragraphs`(1720) 做段落切分。

隐患：`group_region_paragraphs` 计算 `baseline_step` 时取了 `.abs()`（1749-1751），**向上跳与向下跳
无法区分**。所以栏内绘制顺序倒错的 PDF，不仅行序错，段落切分也会跟着错（倒序被当成正常段内步进）。

**冲突点 2 — `layout.rs:1618`（region *之间*）—— 主犯**

```rust
if side_by_side[region_index] {
    let order_key = region_blocks.iter().map(|b| b.seq).min().unwrap_or(usize::MAX);
    order_groups.push((order_key, region_blocks));          // 并排栏：原子组，key = min(seq)
} else {
    order_groups.extend(region_blocks.into_iter().map(|b| (b.seq, vec![b])));   // ← 独立真 bug
}
order_groups.sort_by_key(|(order_key, _)| *order_key);
```

两处问题：

1. **region 之间按绘制序排**。`cut_lines` 几何切分的成果在这一行被丢弃。
2. **非 `side_by_side` 的 region 被拆成逐块**参与全局排序 —— 一根柱子会被邻柱**逐行插花**。
   这是一个与主犯独立的真 bug，`side_by_side` 判据（`regions_are_side_by_side`, 1711，
   `COLUMN_REGION_OVERLAP_FRAC = 0.5`）只覆盖"水平不相交且垂直重叠 ≥50%"的情形，漏网面很大。

**冲突点 3 — `layout.rs:2292` `order_blocks` 的文档谎报**

```rust
fn order_blocks(blocks: &mut [Block]) {
    for (i, b) in blocks.iter_mut().enumerate() { b.number = i; }   // 只编号，不排序
}
```

它的 doc comment 说"[`group_blocks_columned`] performs the content-sequence sort … Image blocks are
appended afterwards, matching the prior `seq == usize::MAX` behavior"。但图像块在
`textpage_core:279-294` 于 `group_blocks_columned` **返回之后**才 push，**从未进入 `order_groups`**，
`seq = usize::MAX` 实际从未参与过任何排序。`model.rs:296` 的 `Block::seq` 文档同样错误。

### A3. `cut_lines` 产出的 region 顺序 —— 半对

递归遍历本身是深度优先、左优先/上优先：X-cut 先左后右（1929/1933）、
`split_y_bands`(2190) 先按 `y0` 排序故 Y-cut 严格 top-first、叶子 push 全在正确位置。

**唯一结构性错位：`spanning` 被 push 在 left 和 right 之间**

```rust
// cut_lines:1929-1933（cut_column_subtree:1974-1978 同构）
cut_column_subtree(lines, &left, width, height, out);
if !spanning.is_empty() {
    cut_spanning(lines, &spanning, width, height, out);      // ← 通栏页眉/页脚夹在两栏中间
}
cut_column_subtree(lines, &right, width, height, out);
```

通栏页眉本该在两栏**之前**，通栏页脚本该在两栏**之后**。目前被 1618 的 seq 排序完全掩盖，是死代码。

### A4. 一条被实测证伪的直觉

> "regions 顺序就是阅读顺序，seq 排序是掩盖 spanning bug 的死代码，删掉即可。"

**错。seq 排序在双栏页上是承重墙。** 实测（Python 逐行移植 `cut_lines` 全家，
在 EUR-Lex 2816 页上验证移植保真度：32014R0596_EN 710 个 region 只有 1 个跨块）：

`cut_lines` 顶层选轴的判据是 `prefer_x = xg >= yg`（1916-1920）—— **段落间距经常宽于栏间白带**，
于是双栏页顶层走 Y-cut，把整页横切成 band，再在每个 band 内 X-cut，
产出 **L-R-L-R 带状交错**的 region 序列。

```
32011L0083_BG p10  x_gut=23.6  y_gut=24.3  TOP_AXIS=Y
   header(seq4419) | 左上(0) | 右上(2135) | 左下(1498) | 右下(3575)
PMC212689 p1       x_gut=29.3  y_gut=None  TOP_AXIS=X
   x0=54(seq33) | x0=228(seq1394) | x0=402(seq0)     ← 最右栏先画
```

**两个语料的差别恰好落在顶层轴向上**：PMC 顶层 X-cut（region 序可信、seq 乱），
EUR-Lex 顶层 Y-cut（region 序不可信、seq 是唯一救星）。

实测代价（EUR-Lex 40 篇 / 2816 页）：

| 变体 | mean lev | mean order |
|---|---|---|
| main | **0.9248** | **0.9771** |
| 单纯 region 保序 | 0.9121 | 0.9639 |
| region 保序 + spanning 分区 | 0.8907 | 0.9415 |

32011L0083 全家崩塌：_EN lev −0.1098、_IT −0.0861、_BG −0.0633、_EL −0.0630、_FR −0.0616。

---

## (b) PyMuPDF 的实际语义（凡标注"oracle 实测"者均在 PyMuPDF 1.27.2 上验证过）

### B1. `sort=False`（默认）—— 不是纯绘制序，也不是纯几何序

- **oracle 实测**：`PYTEXT-010` 的合成页（绘制序 `Bottom(y=100) → Right(y=700,x=400) → Left(y=700,x=72)`）
  PyMuPDF 返回 `'Bottom block\nRight block\nLeft block\n'` —— **绘制顺序**。
  且 `Right`/`Left` 共享基线，被合并进**同一个 block**，所以排 block 元组也救不回来。
- **oracle 实测**：`PMC176547.pdf`（6 页合刊，8 个内容流 + 翻转 CTM 拼版，绘制序 ≠ 阅读序）
  PyMuPDF 的 order = **1.0000**，而我们是 0.5214 —— fitz 在这里**做了几何重排**。
- **oracle 实测**：EUR-Lex / PLoS 双栏与三栏页，fitz 稳定输出"整栏连续、栏按几何左→右"。

**结论：MuPDF 的 stext 在构建 block/line 时沿绘制顺序累积，但随后跑了 segmentation /
reading-order pass；该 pass 在有可辨识的页级栏结构时做几何重排，在退化页（如那个三块合成页）
上保留累积顺序。** 我们没有逐行核对 MuPDF 源码来精确刻画触发条件——这是本文档最大的未知项，
也是 (e) 阶段 2 的前置调研任务。

### B2. `sort=True`

PyMuPDF 按 block bbox 的 `(y0, x0)` 全局重排。我们已对齐（`sorted_plain_text` 按 `(y0,x0)` 排 line；
blocks/words 按 `(y,x)` 排元组）。`PYTEXT-010` 后半段断言
`Left < Right < Bottom` 在两边都通过。**这一路没有问题，本次不动。**

### B3. 我们自己的测试套件里，两条断言互相矛盾

| 测试 | 位置 | 锁死什么 | 几何序能否通过 |
|---|---|---|---|
| `PYTEXT-010` | `python/tests/test_text.py:444` | `sort=False` 必须还原**绘制序**（`Bottom < Right < Left`） | **否** |
| `LAYOUT-ORDER-002` | `crates/pdf-text/tests/layout_unit.rs:340` | 按 **row-major 绘制**（L1,R1,L2,R2）却断言 **column-major 输出**（L1,L2,R1,R2） | **是** |

两条都是 `b6c027a` 新增/改写的。**同一个 commit 同时锁死了"必须是绘制序"和"必须是几何列序"**
—— 这说明当时并没有形成统一的目标语义。这也是本次回归能潜伏 4 个月的根本原因：
没有任何一条测试表达"多栏页的栏序必须几何正确"。

---

## (c) 建议的目标语义

核心主张：**把"结构组装"与"阅读顺序"彻底分层，绘制序只允许出现在最底层。**

| 层次 | 目标语义 | 现状 | 是否需改 |
|---|---|---|---|
| glyph → line | 纯几何（基线聚类 + 前进轴排序） | 几何 | 否 |
| line → block（段落切分） | 纯几何（基线步进 + 缩进），**带符号**，不取 `.abs()` | 依赖 seq 输入序 | **是** |
| block 在 region 内的先后 | 几何 `y`（top-first） | `seq` | **是** |
| region 之间的先后 | 几何阅读顺序 `band → column → y` | `seq` | **是** |
| 同基线相邻 cell 是否合并成一个 block | 保持现状（fitz 兼容） | 已对齐 | 否 |
| `sort=True` | 全局 `(y0, x0)` 重排 | 已对齐 | 否 |

### C1. 绘制序唯一应当保留的位置

**同一条基线上、同一个 block 内部**的片段先后。这是 `PYTEXT-010` 真正在测的东西
（`Right`/`Left` 共享基线且合并进同一 block），也是 fitz 的实际行为。
把绘制序限制在这一层，`PYTEXT-010` 与几何阅读顺序就不再冲突。

### C2. 需要事先定夺的产品问题

pdfspine 的既定目标是 **PyMuPDF 兼容**。那么当"fitz 的行为"与"版面上正确的阅读顺序"分歧时，
以哪个为准？三个选项：

- **选项 1 · 复刻 MuPDF 的 segmentation**。兼容性最好，但需要先逐行读 MuPDF 的
  `stext-para.c` / `stext-device.c`（源码已抓到 scratchpad）。工作量最大，结果最可预期。
- **选项 2 · 自研几何阅读顺序，接受与 fitz 的边界差异**。工作量中等，但需要重写 `PYTEXT-010`
  并显式记录"已知差异"，且每个差异都要有语料证据支撑。
- **选项 3 · 维持现状 + 打补丁**（如已验证的"顶层 X-cut 页用几何序、其余用 seq"）。
  见 (e) 阶段 1.5。工作量最小，但判别式 keys on 内部实现细节，长期会漂移。

**我的建议：选项 1**，理由是 `b6c027a` 的教训恰恰是"自己发明语义又不写下来"。
复刻 MuPDF 至少让"正确"有一个可查证的定义。

---

## (d) 需要改的函数 / 需要重写的测试

### D1. 函数

| 函数 | 位置 | 改什么 |
|---|---|---|
| `cut_lines` | `layout.rs:1900` | ① `spanning` 按 y 拆 above/middle/below，above 排两栏前、below 排两栏后；② **X/Y 优先级**：某层能做出合法 column cut 时，禁止祖先层用 Y-gutter 横切两栏（现状 `prefer_x = xg >= yg` 只是间隙宽度比大小，不是结构性保证） |
| `cut_column_subtree` | `layout.rs:1959` | 同 ①（与 `cut_lines` 同构，必须同步改） |
| `find_column_cut` | `layout.rs:1990` | 当 `spanning` 在纵向真正分割了区域时**拒绝 X-cut**，让 Y-cut 接手 |
| `group_blocks_columned` | `layout.rs:1550` | 核心：region 间排序键改为几何；**所有 region 一律原子**（修掉"非 side_by_side 被拆成逐块 seq"的真 bug） |
| `group_region_paragraphs` | `layout.rs:1720` | `baseline_step` 去掉 `.abs()`（1749-1751），区分向上/向下跳 |
| `regions_are_side_by_side` | `layout.rs:1711` | 连同 `COLUMN_REGION_OVERLAP_FRAC`(102) **删除**（其唯一目的是阻止 seq 排序交错两栏） |
| `order_blocks` | `layout.rs:2292` | 修正 doc comment（它不排序；图像 `seq` 从未参与排序） |
| `Block::seq` 文档 | `model.rs:296` | 同上，图像默认 `usize::MAX` 并非"驱动排序" |

**不要碰**：`split_on_gutter`(998) / `detect_page_gutters`(854) 这条**行级**路径。
`2451922` 只在这里加了 `touching` 判据（`WORD_GAP_FRAC = 0.15`），与块序无关，
且实测使 PMC212689 **+0.0009**。它是无辜的。

### D2. 测试

**必须先统一的两条矛盾断言：**

- `PYTEXT-010`（`python/tests/test_text.py:444`）—— 按 (c)/C1 收窄为
  "同基线同 block 内部保留绘制序"，页级块序改为断言几何顺序。
  **注意：现有断言在 oracle 上是真的**，重写前必须先确认 MuPDF 在该页究竟为何不重排
  （是"没有可辨识栏结构"还是别的条件），否则会写出一条与 fitz 不符的新断言。
- `LAYOUT-ORDER-002`（`layout_unit.rs:340`）—— 已经是目标语义（row-major 绘制 → column-major 输出），
  **保留，并提升为规格性测试**。

**需要复核、预期不挂但必须跑的：**
`readorder_001`~`005`、`cropclip_001`~`003`（`reading_order_round1.rs`）；
`layout_e2e_003/004`（gutter 断行，与本次正交）、`layout_e2e_005`（列优先，目标语义下更强）；
`layout_column_regression_001`~`004`（`layout.rs` 内联 `mod tests`）；
`compat_block_*` 全族（压在 `group_region_paragraphs` 路径上）。

**必须新增的（现在一条都没有）：**

1. **三栏 + 内容流逆序**（先画第三栏），断言输出 A→B→C。这正是 PMC212689 的形态，
   **不锁住必然再次退化**。
2. **通栏页眉 + 两栏 + 通栏页脚**，断言 header → 左栏 → 右栏 → footer。锁 `spanning` 分区。
3. **顶层 Y-cut 的双栏页**（段落间距 > 栏间距），断言仍是整栏连续。锁 X/Y 优先级。
4. **翻转 CTM / 多内容流拼版页**，断言几何序。这是 fitz 赢 PMC176547 的机制。

**测试可见性陷阱**：`fixtures/corpus/` 里的 PLoS / cdc-mmwr / Federal Register
**`cargo test` 完全看不见**，只在 `conformance/` 与 `python/tests/test_longtail1{0,2}.py` 跑得到。
新增测试必须做成 `tests/common/mod.rs` 的**合成 fixture**，否则等于没锁。

---

## (e) 分阶段实施与验证口径

### 阶段 0 · 修语料（前置，不改代码）

PMC 12 篇里 **5 篇配对错误**，不修则所有 order 数字都不可信：

| 文档 | 问题 |
|---|---|
| `PMC176547` / `PMC193606` / `PMC193607` / `PMC212688` | 抽取文本 md5 **完全相同**（`a0a40d14353a`，29814 字符，6 页）——同一份 *PLoS Biology* Vol1 Iss1 *Research Digest* 合刊，四个 nxml 各只是其中一篇 synopsis |
| `PMC176548` | 另一份合刊，同类问题（GT 2715 字符 vs 抽取 29731，f1 仅 0.173） |

成因：`pmc_fetch.py` 对 synopsis 类 PMC ID 下载了整本合刊 PDF。

**动作**：修 `pmc_fetch.py`；把这 5 篇移出 head-to-head 统计。

**为什么关键**：剔除后，干净 7 篇的差距 100% 集中在一篇上——

```
order  Δ合计 −0.1497   PMC212689 = −0.1498 (100.1%)   其余 6 篇 = +0.0001
lev    Δ合计 −0.1414   PMC212689 = −0.1420 (100.4%)   其余 6 篇 = +0.0006
```

**干净篇目上 pdfspine 与 PyMuPDF 阅读顺序打平。** 原报告"输 6 篇、最惨 −0.4786"是坏语料的伪影。

### 阶段 1 · `spanning` 分区（零风险，已验证）

只改 `cut_lines` / `cut_column_subtree` 的 spanning push 位置。此时 seq 排序仍在
→ 纯死代码修正。**已实测：`cargo test -p pdf-text` 252 全绿，PMC 三篇分数逐位不变。**

验证口径：全绿 + 全语料零 diff。**若出现任何 diff，说明对 spanning 的理解有误，立即停下。**

### 阶段 1.5 · （可选）止血补丁

若业务上急需 PMC212689 这类页面正确，可先上"顶层 X-cut 页用 region 下标、其余页用 `min(seq)`"
+ "所有 region 一律原子"。**已实测全部门绿**：

| | main | 补丁 | fitz |
|---|---|---|---|
| PMC mean order | 0.8947 | **0.9750** | 0.9754 |
| PMC212689 | 0.5994 | **0.7434** | 0.7492 |
| EUR-Lex mean lev | 0.9248 | 0.9246 | 0.9292 |
| EUR-Lex mean order | 0.9771 | 0.9769 | 0.9821 |
| born 6 篇 | — | **逐位相同** | — |

门：`cargo test --workspace` 1666 passed / 0 failed；`clippy -D warnings` 通过；`fmt --check` 通过；
`pytest python/tests` 772 passed / 66 skipped / 0 failed（含 `PYTEXT-010` 与 `compat_block_*`）。
patch 在 `scratchpad/reg/fixE.patch`（`+91/−63`），已装好的解释器 `scratchpad/reg/wt-fixE/.venv/bin/python`。

**明确标注为止血**：判别式依赖"顶层选了哪个轴"这个内部实现细节，切分策略一变行为就漂移，
且没有任何测试会捕捉到。若采用，必须在代码注释与 issue 中写明失效条件，并挂在阶段 3 的前置。

### 阶段 2 · 定夺目标语义（调研，不改代码）

1. 读 MuPDF `stext-para.c` / `stext-device.c`（源码已在 `scratchpad/source_fitz_*.c`、
   `stext-device-1.27.2.c`），刻画 reading-order pass 的**触发条件**。
2. 用合成探针在 oracle 上验证该刻画（沿用 `PYTEXT-010` 的 `_raw_content_pdf` 手法）。
3. 产出一份"目标语义规格"，据此重写 `PYTEXT-010`、提升 `LAYOUT-ORDER-002`。

**这一步不产出分数，但它是阶段 3 的唯一合法输入。** 跳过它就会重蹈 `b6c027a` 的覆辙。

### 阶段 3 · 几何阅读顺序（主体重构）

按阶段 2 的规格实现 `band → column → y`，同时修 `cut_lines` 的 X/Y 优先级
（能做出合法 column cut 就禁止祖先层横切）。删 `side_by_side` 全套。

### 阶段 4 · region 内行序改几何 y

含 `group_region_paragraphs` 的 `baseline_step` 去 `.abs()`。
**改动面最大、`compat_block_*` 全族压在这条路径上**，单独一个阶段，可延后。

### 各阶段统一验证口径

| 语料 | 位置 | 看什么 | 当前基线 |
|---|---|---|---|
| PMC 干净 7 篇 | `conformance/gt/corpus-pmc/` | order；**唯一硬指标是 PMC212689** | 0.5994（fitz 0.7492，v0.5.0 0.6454） |
| EUR-Lex 40 篇 | `conformance/gt/corpus-eurlex/` | mean lev / order **不得低于基线** | 0.9248 / 0.9771 |
| born 6 篇 | `conformance/gt/corpus-born/` | 逐位不变（该语料全单页无页眉，**对本议题无诊断力**） | 1.0000 / 0.9803 |
| **govinfo FR 子集** | `conformance/gt/corpus-govinfo/` | **`spanning` 修复的唯一有效验收集**：running header 的秩 → 0 | 现状 **39/166 页（23%）**把通栏 header 排进正文中间，fitz **0/166** |
| 300 文档语料 | `conformance/` | 差分为主，`cargo test` 看不见这些文档 | — |
| 单元/集成 | `cargo test --workspace` + `pytest` + `clippy -D warnings` + `fmt --check` | 全绿 | 1666 / 772 |

**注意**：`spanning` 修复**不要用 EUR-Lex 的 lev 验收**——EUR-Lex 的 `gt_text` 把 running header
整个剥掉了，页眉排在页首还是页尾都是多余 token，收益结构上为 0（实测 −0.001）。

---

## 附录 A · 二分证据

同一份主仓 `run_gt.py` + 同一 oracle，只换 `--python`：

| commit | PMC176547 | PMC212688 | **PMC212689** |
|---|---|---|---|
| v0.4.0 `209d779` | 1.0000 | 0.9910 | 0.6454 |
| v0.5.0 `c386b27` = `b6c027a^` | 1.0000 | 0.9910 | **0.6454** |
| **`b6c027a`** | 0.5214 | 0.6600 | **0.5985** ← 跌点 |
| `bdf8d1d` / `d7135f0` | 0.5214 | 0.6600 | 0.5985 |
| `2451922` | 0.5214 | 0.6600 | 0.5994（**+0.0009**） |
| main `75a1ace` | 0.5214 | 0.6600 | 0.5994 |

`b6c027a` 对干净 7 篇是**一笔交易**：6 篇小赚（lev +0.0006~+0.0029），1 篇大亏（−0.046）。
mean order 0.9455 → 0.9391。

## 附录 B · PMC212689 失效形态

difflib 匹配块尺寸直方图 `237,160,144,128,116,110,104,99,87…`，
**1872/1920 匹配 token 落在 size≥10 的块里，size=1 碎块仅 11 个**
→ **块级整段挪位，不是左右栏逐行交错**。

反向 n-gram 跳变：我们 6 次、fitz 3 次；其中 `gt@504` 与 `gt@1720` **两边都跳且 delta 相同**
（版式本身的歧义，非我方缺陷），**pdfspine 独有的只有 3 处**。

## 附录 C · order 指标的读法

```python
shared  = sum((Counter(ht) & Counter(rt)).values())        # 分母 = 多重集交集，与顺序无关
matched = sum(b.size for b in difflib.SequenceMatcher(None, ht, rt, autojunk=False).get_matching_blocks())
return matched / shared                                     # 任一为空或 shared==0 → 1.0
```

- 两家都打 `page.get_text("text")` 逐页 `"\n".join`，**都没传 `sort=True`** → 对比公平。
- **抽取内容缺失几乎不惩罚 order**（分母同步缩小）→ order 只在 content 分数也高时可信。
- **敏感度与 |GT| 成反比**：284 token 的 GT 上一次整块调换吃掉 47.9 分；9219 token 上只值约 2 分。
- `_TOKEN_CAP = 50000`，PMC 最大 GT 9219 token，**截断未触发**。
- GT 口径（`jats_text.py`）只含标题 + 摘要 + 正文，**排除**参考文献/表格/图注/公式/脚注/`<xref>`；
  抽取端却全抽 → PMC 上两家 lev 都只有 0.5 上下是**地板效应，不是抽取质量**。

## 附录 D · 与本议题正交、建议单独立项

1. **EUR-Lex 的真正失分点：2 列对照表按栏读 vs GT 按行读。** 32014R0596 家族 8 篇的
   −0.013~−0.017 lev，**98~100% 来自附录 p55–60**；32011L0083 家族 74~90% 来自最后 2~3 页。
   这是"多栏阅读顺序"与"表格行序"的语义冲突，**栏序全对也拿不回分**。
   方向：放宽 `is_table_dominant`（现要求 `TABLE_MIN_CELLS_PER_BASELINE = 3`，2 列对照表永远进不去）
   或对"两栏且行行对齐"的 region 走 row-major。**EUR-Lex 上 ROI 远高于本文所有条目。**
2. **`jaccard` 系统性小输**：干净 7 篇负 6，且 76% 差距来自 PMC212689 之外的篇目
   （各篇 −0.001~−0.002）。词表级差异，与阅读顺序无关。
3. **首字下沉行合并缺陷**：`PMC212689 p0` 块 `(54.0,151.7,203.0,201.6)` 输出为
   `'Cedaormlieesstt iicnanteodv a1t0io,0n0s0. Iyte waarss ago'` —— 两条基线被逐字符交织。
   推测首字下沉大写 "C"（跨 3 行）撑大行 bbox 后按 x 排序所致。全语料 17 页仅此 1 例。
4. **通栏行被沿切割线物理切成碎片**：Federal Register 上页脚被切 5 片散落；
   页眉页脚碎片数是 fitz 的 1.8~1.9 倍。修 spanning 时应一并处理。

## 附录 E · 复现资产（scratchpad，主仓工作区未动）

- `verify/repro.py` —— 按 `run_gt.py` 口径复现单篇打分（GT / pdfspine / fitz / score_all）
- `reg/fixE.patch`（止血补丁 `+91/−63`）、`reg/fixD.patch`、`reg/layout_stepA.rs`、`reg/layout_stepB.rs`
- `reg/wt-{v040,v050,b6c,bdf,before,at,fix,fixB,fixE,probe}/` —— 各版本 worktree + 已装好的解释器
  （`target-*` 已删，解释器仍可用；需重新编译时要重建 target）
- `reg/gt-pmc-*.json`、`gt-eurlex-{fixB,fixD,fixE}.json`、`gt-born-fixE.json`
- `span/xycut.py` —— `cut_lines` 全家的 Python 逐行移植（`mode="buggy"` / `"fixed"`）
- `ord/*.sidebyside.txt` —— 双引擎块序并排
- `source_fitz_stext-{device,para,output}.c`、`stext-device-1.27.2.c` —— 阶段 2 调研用的 MuPDF 源码

## 2026-09-05 修复记录（阶段 1 + 阶段 1.5 落地，阶段 2 黑盒结论）

代码基线 `a45b66d`（main，含 09-03 之后落地的 `aaee2a9` 两列对照表逐行读取）· oracle PyMuPDF 1.28.2 ·
机器与 5 个并行 agent 共享 CPU（本节数字全部是确定性的抽取/打分结果，不含时间基准）。
提交的是下文的**变体 e**；变体 a–d 的数据保留在"变体对比"一节供后续阶段使用。

### 改了什么（`crates/pdf-text/src/layout.rs`，`+151/−26`）

1. **阶段 1 · `spanning` 分区**：`cut_lines` / `cut_column_subtree` 共用新的 `emit_column_cut`，
   把一次 column cut 的 spanning 行按几何拆成 `above / middle / below`（`partition_spanning`），
   `above` 排在两栏之前、`below` 排在两栏之后。判据：spanning 行的 `y1 ≤ 栏体顶 + 半行` 为 `above`、
   `y0 ≥ 栏体底 − 半行` 为 `below`，其余 `middle`。"栏体"的上下界只由两类过滤后的栏行决定：
   - 只数**宽度 ≥ 所在栏 50%** 的栏行（`SPANNING_COLUMN_LINE_MIN_WIDTH_FRAC`）。OJ 首页左上角的页码
     "PL / L 304/64" 与右上角的日期都落在栏内、位于居中标题之上；若把它们算作栏体，`32011L0083_PL p0`
     的标题块会被判成 `middle` 而排到整个左栏之后（变体 b 实测该篇 lev/order 各 −0.010）。
     FR 的竖排边注（x 18–23、高 130pt）同理会阻止页脚成为 `below`。
   - **不计入含 spanning 行的"页眉/页脚行"**（高度 ≤ 2 个典型行高的 band，`SPANNING_MARGIN_ROW_MAX_HEIGHT`）。
     FR 的页眉被行级 `split_on_gutter` 切成逐栏碎片（附录 D4），落在栏内的宽碎片
     "Friday, January 2, 2026 / Contents" 会把栏体顶抬到页眉自己的行，使跨栏的另一半碎片变成
     `middle`（变体 d 实测 FR 误排 331/2492，变体 b/e 为 64）。
   - 反过来不能用"没有栏行在其上方"这种逐行判据（变体 b/c）：`column_gutter` 的 tol 会把 OJ 右栏首行的
     序号 "(32)" 当作跨栏行，它与正文首行同高，逐行判据把它判成 `above` 而排到左栏之前（`32011L0083_PL p4`）。
2. **阶段 1.5 · 止血补丁**：`cut_lines` 返回根节点是否做了 column cut；`group_blocks_columned`
   在**根为 X-cut** 的页上按 region 下标（几何 DFS 序）排序且每个 region 原子；**其余页保持
   `b6c027a` 的原逻辑逐字节不变**（side-by-side region 原子按 `min(seq)`，其它 region 逐块按 `seq`）。
   与本文 (e) 阶段 1.5 的描述有一处**有意偏离**：没有采用"所有 region 一律原子"。实测该变体（变体 a）
   在根为 Y-cut 的页上把混栏叶子 region 整体搬动：`32011L0083_EL p10` 中 region
   {ιβ), εμπορικών, β), τη γεωγραφική} 横跨两栏（band 内 column cut 失败），原子化后右栏的 `β)…` 两块被
   拖到左栏 `ιγ)…` 之前；逐块 `seq` 排序恰好在修复这类叶子。EUR-Lex 上变体 a 的
   `32019R0881_{BG,DE,EL,PL}` order 各 −0.013~−0.016、`32011L0083_PL` −0.010，均由此机制造成。
3. 文档修正：`order_blocks` / `Block::seq` 的 doc comment 不再声称图像块参与排序；`cut_lines` 的
   doc comment 不再说"最终顺序由 seq 决定"。
4. 新增合成 fixture 测试（`crates/pdf-text/tests/reading_order_round1.rs`）：
   `readorder_006`（三栏、先画第三栏 → A→B→C，锁 PMC212689 形态）、
   `readorder_007`（通栏页眉+两栏+通栏页脚、页眉页脚最后画 → header→左→右→footer，锁 spanning 分区）、
   `readorder_008`（段落间距 > 栏间距的根 Y-cut 双栏页、按阅读序绘制 → 整栏连续，锁"Y-root 保留 seq"这条取舍）。
   `LAYOUT-ORDER-002`、`PYTEXT-010`、`compat_block_*` 全部原样通过。

### 基线复现（修复前，worktree `a45b66d`）

| 语料 | 本次复现（pdfspine） | 09-03 报告 | 一致？ |
|---|---|---|---|
| PMC 干净 7 篇 | lev 0.7243 / f1 0.7808 / jaccard 0.6101 / order 0.9391；PMC212689 lev 0.5630 / order 0.5994 | 0.724 / 0.781 / 0.610 / 0.939；0.563 / 0.599 | 逐位一致（磁盘上的 `corpus-pmc/manifest.json` 已只含干净 7 篇，即阶段 0 已在语料侧完成） |
| born 6 篇 | 0.9803 / 0.9803 / 0.9652 / 1.000 | 同 | 逐位一致 |
| EUR-Lex 40 篇 | lev 0.9371 / f1 0.9706 / jaccard 0.9293 / order 0.9772（fitz 0.9396 / 0.9704 / 0.9284 / 0.9800） | `GT-REPORT.md` 中 9 篇不同 | **不一致，已解释**：`32011L0083_*`、`32014R0596_*` 8 篇在 09-03 之后被 `aaee2a9`（两列对照表逐行读取，即附录 D1）抬高；`32006L0112_BG` 仅 pdfminer 末位 ±0.001。本文 (a)/A4 引用的 "0.9248 / 0.9771" 来自诊断时的 scratch 打分口径，与 `run_gt.py` 的 40 篇均值不可直接比较。 |
| govinfo FR | 12 期（2026-01-02…01-20，`fetch_govinfo.py --collections FR --per 12`），2492 个带 running header 的页：**850 页（34.1%）**把页眉排进正文之后；fitz 64/2517（2.5%） | 39/166（23%）；fitz 0/166 | 样本不同（本文诊断时的 166 页语料未保留），比例同量级 |

FR 的页眉判定：`get_text("blocks")` 中 `y0 < 60` 且匹配 `Federal Register|Vol\. \d+, No\. \d+ /` 的**第一个**块；
"误排" = 有正文块（`y0 ≥ 页眉 y1`）排在它前面。pdfspine 会把页眉沿栏切割线切成 2~4 块（附录 D4：
530/2492 页碎片化，fitz 0），因此按碎片匹配，否则 pdfspine 侧漏检 400+ 页。

### 修复后（变体 e，同一套脚本、同一 oracle）

| | 修复前 | **修复后** | fitz |
|---|---|---|---|
| PMC 7 篇 mean lev / f1 / jaccard / order | 0.7243 / 0.7808 / 0.6101 / 0.9391 | **0.7439 / 0.7808 / 0.6101 / 0.9600** | 0.7445 / 0.7809 / 0.6125 / 0.9605 |
| PMC212689 lev / order | 0.5630 / 0.5994 | **0.7003 / 0.7456** | 0.7050 / 0.7492 |
| PMC 其余 6 篇 | — | 四位小数逐篇不变 | — |
| born 6 篇 | 0.9803 / 0.9803 / 0.9652 / 1.000 | 逐位不变 | 同 |
| EUR-Lex 40 篇 mean lev / f1 / jaccard / order | 0.9371 / 0.9706 / 0.9293 / 0.9772 | **0.9372 / 0.9706 / 0.9293 / 0.9773** | 0.9396 / 0.9704 / 0.9284 / 0.9800 |
| 　EUR-Lex 单篇变化 | — | `32006L0112_BG` lev +0.0046 / order +0.0047；`32011L0083_PL` +0.0002；其余 7 篇 ±0.0003 以内 | — |
| govinfo FR 页眉误排页数 | 850 / 2492（34.1%） | **64 / 2492（2.6%）** | 64 / 2517（2.5%） |

FR 剩余 64 页与 fitz 的 64 页几乎重合：各期 p1（"The FEDERAL REGISTER (ISSN…)" 信息页）与 p4/p5（Contents / CFR
Parts 页）等根为 Y-cut 的页，本补丁不触碰。页眉碎片化（530 页）未变，属附录 D4。
已知残余：OJ 右栏的序号列 "(32) (33) (34)…" 被 `column_gutter` 的 tol 判成跨栏行，作为 `middle` region 整体排在
左栏之后、右栏正文之前，序号与其段落分离（基线按块 seq 时是交错正确的）；只影响单 token，阶段 3 的 band 交错应一并处理。

### 300 文档冻结清单（`corpus-diff/baselines/glyph-geometry-2026-09-05-manifest.json`，SHA-256 逐一校验，每篇前 20 页，共 1887 页）

text / dict / rawdict 三种投影的逐页 SHA-256：**42/300 篇、285/1887 页变化**（三种投影同页同变）。按目录：EUR-Lex 17 篇、
robustness(govdocs1) 23 篇、`fixtures/corpus/usgs-fs20183024` 1 篇、fintabnet 1 篇。归因用了**第三个诊断构建**
（"仅 region 原子、不改序、不分区"，即变体 a 减去几何序）做三方对照：

| 机制 | 页数 | 说明 |
|---|---|---|
| 根 X-cut 页：region 序由 `min(seq)` 改为几何 DFS 序 + spanning 分区 | 285 | 283 页在"仅原子"构建上与基线逐字节相同（不是原子化引起），2 页两者皆变；Y-root 页的排序代码路径未变 |
| 　其中纯块置换（块集合不变，只换顺序） | 284 | EUR-Lex：OJ 的 running header（最后绘制）从页尾移到页首（如 `32006L0112_BG p1-3`），首页标题块在页眉之后、正文之前；govdocs1：NTSB 表单、USGS 地图标注等"绘制序与几何无关"的页按栏几何序输出（`govdocs1-00007 p6`、`-00012 p0`） |
| 　其中块集合变化（同一行集被切成不同块） | 1 | `32013R0575_DE p16`：两条脚注原为 1 块，现为 2 块（text 也变）。原因：`cut_spanning` 现在分别作用于 above/middle/below 子集，子集各自计算 `typical_line_height` 与 band 阈值 |
| 与变体 b 的差异 | 47 页 | 全部来自分区判据的改进（标题块/页眉碎片的归属），241 页与变体 b 相同 |

### 变体对比（后续阶段的数据）

| 变体 | 内容 | PMC mean order（fitz 0.9605） | PMC212689 lev / order（fitz 0.7050 / 0.7492） | FR 误排（fitz 64/2517） | EUR-Lex 40 篇 mean lev / order（基线 0.9371 / 0.9772，fitz 0.9396 / 0.9800） | 300 文档变化 |
|---|---|---|---|---|---|---|
| a | 本文 (e) 原版阶段 1.5：所有 region 原子 + X-root 几何序 + 逐行 spanning 分区 | 0.9596 | 0.6982 / 0.7434 | 64 / 2492 | 0.9355 / 0.9755（`32019R0881_*` −0.013~−0.016，`32011L0083_PL` −0.010） | 83 篇 / 519 页（231 页仅由原子化引起，全是 Y-root 页） |
| b | a 去掉 Y-root 页的原子化 | 0.9596 | 0.6982 / 0.7434 | 64 / 2492 | 0.9369 / 0.9770（`32011L0083_PL` −0.010：首页标题块排到左栏之后） | 41 篇 / 287 页 |
| c | b + 逐行判据只数宽栏行 | 未跑完 | — | — | `32011L0083_PL p4` 的 "(32)" 排到左栏之前，判据作废 | — |
| d | b + 栏体上下界（宽栏行） | 0.9600 | 0.7003 / 0.7456 | **331 / 2492**（页眉碎片抬高栏体顶） | 未跑 | 42 篇 / 285 页 |
| **e（提交）** | d + 含 spanning 行的页眉/页脚行不计入栏体 | **0.9600** | **0.7003 / 0.7456** | **64 / 2492** | **0.9372 / 0.9773** | 42 篇 / 285 页 |

### 阶段 2 · 黑盒探针结论（未读 MuPDF 源码，与 README 的 clean-room 声明一致）

用 `PYTEXT-010` 的 `_raw_content_pdf` 手法合成 9 个已知绘制序的单页 PDF，在 oracle（PyMuPDF 1.28.2）上跑
`get_text("text")`（默认 flags，`sort=False`）：

| 探针 | 绘制序 | fitz 输出 |
|---|---|---|
| 两栏、先画右栏 | R0..R7 L0..L7 | **R0..R7 L0..L7**（不重排） |
| 两栏 + 通栏页眉最后画 | L R H | L R **H**（页眉留在最后） |
| 通栏页脚最先画 | F L R | **F** L R |
| 三栏按 3,2,1 画 | C B A | **C B A** |
| 单栏两段、先画下段 | B A | **B A** |
| 两栏按行主序画（同基线） | L0 R0 L1 R1… | L0 R0 L1 R1…（且合成 1 个 block） |
| 两栏行主序 + 宽段落间距 | LA0 RA0 … | 行主序不变 |
| `PYTEXT-010` 形态 | BB RR LL | BB RR LL |
| 两栏各 2 行、先画右栏 | R L | R L |

**PyMuPDF 默认路径没有任何几何重排：块序 = 绘制序**（同基线片段合并进同一 block）。本文 (b)/B1 的
"fitz 做了几何重排"推断来自 `PMC176547`——一篇已被隔离的错配语料，不成立。1.28 提供 opt-in 的
`TEXT_SEGMENT`：探针 6（行主序）在该 flag 下变为整栏连续，但探针 1（先画右栏）仍输出 R 先于 L——
即使开启分段，栏与栏之间仍按绘制序。

**PMC212689 的真实机制**：p0 绘制序最前的 glyph 是右下角的 running footer
"Volume 1 | Issue 1 | Page 015"（x 455–558，落在右栏 region 内）。fitz 只把这一小块排到最前、其后按绘制序
（= 阅读序）输出三栏；`b6c027a` 用 region 级 `min(seq)` 把**整个右栏**带到最前——是 region 级 `min(seq)`
对单个早绘制 glyph run 的放大，不是"内容流整栏逆序"。

**对 (c)/C2 三选项的影响**：选项 1"复刻 MuPDF 的 segmentation"在默认路径上就是复刻绘制序，等于回到
`b6c027a` 的语义（只是粒度从 region 降到 block），无法解决行主序/翻转 CTM 的页；本次修复实际走的是选项 2
（自研几何序，限于 X-root 页）并已把与 fitz 的边界差异记录在上表。阶段 3 若推进，建议明确以"几何阅读序"为
目标语义，`PYTEXT-010` 收窄为"无可辨识栏结构的页保留绘制序"。

### 本次改变 / 未改变的取舍

- **改变**：`PRD-NEXT.md` P3-1r 的 "accepted won't-fix" 依据（"任何帮助 PMC212689 的改动都会回退 PMC212688 −0.19
  与 PMC176547 −0.02"）中的两篇正是阶段 0 隔离的错配语料；干净 7 篇上本次 PMC212689 +0.146 order、其余 6 篇
  四位不变。该标注的前提已不成立（由协调者改 PRD）。
- **未改变**：Y-root 页仍是 `b6c027a` 的绘制序语义（`PYTEXT-010` 原样通过，`readorder_008` 锁住）；region 内行序仍按
  `seq`（阶段 4）；页眉碎片化（D4）、首字下沉交织（D3）、两列对照表（D1，`aaee2a9` 已部分处理）均未触碰。
- **失效条件（止血补丁的自知之明）**：判别式是"根节点选了 X 轴"。`prefer_x = xg >= yg` 一旦改动（阶段 3 的 X/Y
  优先级），哪些页走几何序就会变，`readorder_006/007` 只锁 X-root 形态、`readorder_008` 只锁 Y-root 形态，
  两者之间的迁移没有测试覆盖。阶段 3 落地时应删除该判别式而不是叠加条件。spanning 分区的三条过滤规则各自
  对应一个语料形态（OJ 首页、OJ 序号列、FR 页眉碎片），没有统一原理，阶段 3 的 band 交错应取代它们。

### 门禁

`cargo fmt --check` ✓ · `cargo clippy --workspace --all-features -- -D warnings` ✓ · `cargo test --workspace --all-features`
1705 passed / 0 failed · `pytest -W error --doctest-modules python/pdfspine python/tests` 811 passed / 66 skipped。

### 复现资产（`/Volumes/ExternalSSD/tmp/readorder/`，不入库）

`ro_digest.py`（三投影逐页摘要）、`ro_compare.py` / `ro_threeway.py` / `ro_overlap_e.py`（差分与三方归因）、
`ro_fr_header.py`（FR 页眉秩）、`ro_probe.py` / `ro_probe2.py`（阶段 2 探针）、`gt-*-{before,after,b,d,e}.json`、
`compare-{after,b,d,e}.json`、`fr-header-{base,after,b,d,e,fitz}.json`、`govinfo-fr/`（12 期 FR PDF + manifest）。
逐页摘要目录与各变体 wheel 已按任务要求删除。

## 2026-09-09 阶段 3 + D4 落地记录（阶段 4 实测放弃）

代码基线 `base` = main `72b1d4a` 的冻结 wheel · oracle PyMuPDF 1.28.2 · 分支 `worktree-agent-ae07f5282e4af72f5`，
最终 HEAD `372213a`（阶段 3 `2dcbea5` + D4）· 打分资产在 `/Volumes/ExternalSSD/tmp/ro34/`（不入库）。
本轮承接 2026-09-05 的阶段 1 + 1.5，落地**阶段 3**（几何 band → column → y）与 **D4**（FR 页眉行级去碎片），
**阶段 4**（region 内几何行序）实测后放弃。退役 `HANDOFF-reading-order-3-4.md`（内容并入本节与上文）。

### 改了什么

**阶段 3（`2dcbea5`，`crates/pdf-text/src/layout.rs`）** —— 5 条规则（下文按 R1–R5 引用）：

- **R1 `find_column_cut` 整条谷带分类**：`column_gutter` 返回 `(宽, 中点)`，取 `lo = at − w/2, hi = at + w/2`；
  只有 `x0 < lo − 0.5 && x1 > hi + 0.5`（覆盖整条谷带）的行才算 spanning，其余按 bbox 中心归左/右栏。
  取代上一轮失败的"逐行判据"（变体 c），修右栏序号 "(32)" 起点落在谷带被误判 spanning。
- **R2 `cut_lines` 合法 column cut 永远优先于 band(Y) cut**：删 `prefer_x = xg >= yg`。段落间距宽于栏距时旧逻辑把
  双栏横切成 band（`32011L0083_BG p10`）；column cut 有结构性保证（两侧 substantial、跨谷行 ≤ 10 %），band gap 只是空白宽度。
  `cut_lines` 不再返回 `bool`（"根是否 X-cut"判别式连同其唯一消费者一起删）。
- **R3 `emit_column_cut` spanning band 划行**（取代 `partition_spanning` 与三条过滤规则、
  `SPANNING_COLUMN_LINE_MIN_WIDTH_FRAC`、`SPANNING_MARGIN_ROW_MAX_HEIGHT`）：spanning 行按 `split_y_bands`
  （min_gap 1.3·typ_h）分 band，栏行行号 = 其下方 band 数，发射序 row0-L, row0-R, band0, row1-L, row1-R…；
  页眉/页脚天然是 row0 为空 / 末行为空的 band。`const SPANNING_BANDS_PARTITION_ROWS: bool` 保留 float 分支
  （中间 band 夹在整左栏与整右栏之间，即上一轮语义），翻转一行即可打第二个 wheel。**定为 `true`**（见变体表 V1 vs V2）。
- **R4 `group_blocks_columned` region 全原子 + XY-cut DFS 序**：删 `regions_are_side_by_side`、
  `COLUMN_REGION_OVERLAP_FRAC`、`side_by_side`、`order_groups`、`root_column_cut`；region 之间不再看绘制序
  （band 上→下、column 左→右）；region 内仍 `sort_by_key(seq)`（阶段 4 才改）。`is_table_dominant` 单 region 路径不变。
- **R5 语义取舍**：全页几何序（含无栏结构页），绘制序只保留在"同一 block 内共基线片段"。

改的既有测试：`PYTEXT-010`（`Right < Left < Bottom`）、`PYTEXT-018`（clip 内 `Upper\nLower`）、
`PYOCG-047`（sorted 比较 + 几何序断言）；新增 `readorder_009`（谷带内起笔的 "(32)" 留右栏）、`readorder_010`
（通栏标题划两行：L上→R上→标题→L下→R下）、`readorder_011`（无栏页、页脚先画 → 几何序）、`readorder_012`
（标题 band 后画 + 段距 > 栏距双栏 → 标题→整左→整右）。删除 `partition_spanning`、`cut_spanning`、
`regions_are_side_by_side`、`order_groups`、`root_column_cut`；`cut_lines` 不再返回 bool。细节看 `git show 2dcbea5`。

**D4（最终 HEAD `372213a`，FR 页眉行级去碎片）**：`detect_page_gutters` 返回谷带 `Gutter{lo, hi}`（不再只给中点）；
`split_on_gutter` 仅当本 run 自己的空白 gap ≥ 0.8·谷宽（两侧 glyph 未侵入谷带）才切。合并的 L1 + R1 行 gap ≥ 谷宽会切；
页眉普通词距 ≪ 谷宽不切。`is_heading`（大字号）保护不变。新增 `layout_e2e_006`。细节看 `git show 372213a`。

### 基线复现（`.venv-base` = main `72b1d4a`；`ro34/summarize.py base` 可复核）

| 语料 | pdfspine | fitz |
|---|---|---|
| PMC 干净 7 篇 lev / order | 0.7439 / 0.9600 | 0.7445 / 0.9605 |
| PMC212689 lev / order | 0.7003 / 0.7456 | 0.7050 / 0.7492 |
| born 6 篇 lev / order | 0.9803 / 1.0000 | 同 |
| EUR-Lex 40 篇 lev / order | 0.9372 / 0.9773 | 0.9396 / 0.9800 |
| govinfo FR 误排 / 碎片化 / 均块数 | 64/2492 / 530 / 1.58 | 64/2517 / 0 / 1.02 |

### 五个变体的数字表

口径：**V1** = 阶段 3（`2dcbea5`，`SPANNING_BANDS_PARTITION_ROWS = true`）；**V2** = 阶段 3 但 const `= false`（float 语义）；
**V3** = 阶段 3 + 阶段 4（阶段 4 `90de9c5`，region 内几何行序 `sort_region_lines`，已从分支移除，本地 tag `ro-stage4-dropped`
仅供本记录复核）；**V4** = 阶段 3 + D4 = 最终 HEAD `372213a`。数字可用 `ro34/summarize.py <tag>` 复核（tag：base/v1/v2/v3/v4）。

| 指标 | base | **V1（阶段 3）** | V2（float） | V3（+阶段 4） | **V4（+D4，HEAD）** | fitz |
|---|---|---|---|---|---|---|
| PMC 7 篇 order | 0.9600 | 0.9600 | 0.9596 | 0.9357 | 0.9600 | 0.9605 |
| PMC 7 篇 lev | 0.7439 | 0.7438 | — | — | 0.7438 | 0.7445 |
| PMC212689 order | 0.7456 | 0.7456 | 0.7434 | 0.7083 | 0.7456 | 0.7492 |
| PMC176546 order | 0.9950 | 0.9950 | — | 0.8628 | 0.9950 | — |
| EUR-Lex 40 lev | 0.9372 | **0.9375** | 0.9357 | — | 0.9375 | 0.9396 |
| EUR-Lex 40 order | 0.9773 | **0.9777** | 0.9757 | 0.9637 | 0.9777 | 0.9800 |
| born order | 1.0000 | 1.0000 | — | 见¹ | 1.0000 | — |
| FR 误排 / 2492 | 64 | 30 | 436 | 23 | **24** | 64/2517 |
| FR 页眉碎片化页 | 530 | 367 | — | — | **247** | 0 |
| FR 均块数 | 1.58 | 1.57 | — | — | 1.51 | 1.02 |
| 300 文档 digest 变化 | — | 143 篇/1234 页（相对 base） | — | 195 篇/558 页（相对 V1） | 20 篇/49 页（相对 V1） | — |

¹ V3 下 born `2col-justified` order 1.0000 → 0.4947、`2col-narrow-gutter` 1.0000 → 0.5116（两栏逐行交错）；其余单栏篇目不受影响。

**结论**：V1 全面达标（PMC order ≥ 0.9600、PMC212689 ≥ 0.7456、EUR-Lex lev ≥ 0.9372 / order ≥ 0.9773、born 逐位不变、
FR 误排 ≤ 64），故 `SPANNING_BANDS_PARTITION_ROWS` 定为 `true`——V2 的 float 语义在 PMC order（0.9596，跌破 ≥ 0.9600）、
PMC212689（0.7434）、EUR-Lex（0.9357 / 0.9757，跌破底线）与 FR（436）四项全面劣于 V1；HANDOFF 预留的 V3 变体（单行 band 划行、
多行 float）因 V1/V2 无互有胜负而不需要。**V4（V1 + D4）的全部 GT 分数与 V1 逐位相同**，只动 FR 碎片与 49 页页眉切分。

### 阶段 3（V1）归因摘要（`ro34/attribution-v1.md` 的浓缩）

**净收益**：EUR-Lex 29 涨 / 8 平 / 仅 3 跌（全 ≤ 0.005）；FR 误排 64 → 30（真修 38 页）；born/PMC 逐位不变；
300 文档 digest 143 篇 / 1234 页变化 = 1005 页纯置换 + 229 页块集合变化，**文本零丢失**。1234 页分两类：

- **1005 页纯置换（块集合不变、只换序）**：全量 right-before-left 逆序扫描 + 18 页抽样坐标核对，判定**全部良性**
  （paint-order 修复 / 无栏页几何重排），正文层面 0 页栏序回归。975 页 band_inv 不变、28 页 V1 更少（含地图/财务表更几何）、
  仅 2 页 V1 更多（`32006L0112_BG p8` 引导点 TOC 页码列先于条目、`govdocs1-00020 p19` 页眉日期戳先于标题，均外围家具级瑕疵）。
  典型：OJ running header（最后绘制）从页尾移到页首（`32018R1725_BG p3`）；正确双栏 `32013R0575_PL/DE p17` 列主序、左先右后。
- **229 页块集合变化（re-segmentation，非增删）**，按现象分 5 类：(a) 顶部整宽栏眉按栏距拆成"日期 | 刊名 | OJ 号"**52** 页；
  (b) 底部页脚/脚注重切 **14** 页；(c) 正文原子化 MERGE **104** 页（其中 72 页是 EU 法规"(NN) 序号并入段落"）；
  (d) 正文原子化 SPLIT **48** 页；(e) 等块数混合重切 **11** 页。整体 merge 111 / split 104 / eq 14。
  **零文本丢失核实**：229/229 页词多重集相等且去空白字符多重集相等（异常 0 页）；另 4 页几何-only（`text` 逐字节相同）。

**3 篇 EUR-Lex 退化定位**（全 ≤ 0.005；逐页 swap 累加与整篇 delta 吻合 < 2e-5）：

| doc（整篇 Δorder） | 退化页 | 在 digest? | GT 期望 | V1 实际 | 规则 | 判断 |
|---|---|---|---|---|---|---|
| `32008L0048_EL`（−0.0033） | p21–23,26（SECCI 表单，> p20） | 否 | 行主序表 | 列主序，短右值甩到栏尾、与标签分离 | R2(+R4) | 可接受 / 表格识别缺口 |
| `32013R0575_EL`（−0.0011） | **p0**（封面 + recital） | 是 | 列主序流 | 上/下 band 交错，(2) 与 (1) 续 印在 (1) 开头之前 | R4(≈R3) | **轻微 bug** |
| `32008L0048_BG`（−0.0005） | p24,22（SECCI 表单，> p20） | 否 | 行主序表 | 列主序，值与标签分离 | R2(+R4) | 可接受 / 表格识别缺口 |

关键修正：EL/BG 的退化**不在 digest 覆盖的前 20 页**，而在附件 SECCI 标签/值表单页；前 20 页那些"纯置换" recital 页对 order 的
贡献恰为 0.0000（唯一被置换的是每页页眉，而 GT 剥掉页眉）。另 `PMC212319` lev −0.0004 是单篇微抖动，与 SECCI 无关。

**FR 误排 64 → 30 的 "34 = 38 − 4"**：join 2492 个共有 (doc, page)——**38 页真修**（base `header_in_middle`、body_before = rank
1–20 → V1 页眉沉为 row-0 spanning band 提到最前、body_before = 0）、**4 页新退化**（base 正确 rank0/bb0 → V1 把整宽页眉几何切进
某列、排到该列若干正文块之后：`FR-2026-01-13 p144/p146`、`-01-15 p382`、`-01-20 p164`），64 − 38 + 4 = 30。V1 剩余 30 全是
`header_in_middle`（0 header_last，页眉从不甩到页尾）、band_blocks 全 = 2（不属 D4 碎片）；其中 26 页是与 fitz 共同的难点（base 就
误排、非阶段 3 造成），4 页恰是上述新退化（fitz 全对）。碎片化 530 → 367 与误排是**正交**的两轴（367 碎片页里 misplaced = 0、
30 误排页里碎片 = 0，零重叠），碎片属 D4。

### 阶段 4 数据与放弃理由（V3 = 阶段 3 + `90de9c5`）

阶段 4 按 `ro34/stage4-spec.md` 让 region 内改按几何行序（`sort_region_lines`，主方向 cross 排行、行内仍 seq、保留 `.abs()`）。
实测 V3：born `2col-justified` order 1.0000 → 0.4947、`2col-narrow-gutter` 1.0000 → 0.5116（两栏逐行交错）；PMC 0.9600 → 0.9357
（`PMC176546` 0.9950 → 0.8628）；PMC212689 order 0.7456 → 0.7083；EUR-Lex order 0.9777 → 0.9637（`32011L0083_PL` −0.0993 等）；
FR 误排 30 → 23（唯一收益，仅 7 页）；digest 相对 V1 195 篇 / 558 页变化。**根因**：HANDOFF §6 预警的风险成真——column cut 失败的
双栏 region 在 region 内按几何行序发射后变成逐行交错（born 两栏、PMC 三栏 region 首当其冲）。收益（FR 7 页）远小于代价，**放弃阶段 4**：
commit `90de9c5` 已从分支移除，本地保留 tag `ro-stage4-dropped` 仅供本记录复核。未来若重做，须先加"region 内无并列列结构"守卫
（同一 y 行内出现 x 不相交的两条行即回退到 seq 序）再测。

### 后续该修（按收益，均未实现）

1. **限制 R3/R4 的横向 band 切分，不要把"两条实质并列的连续正文栏"切成堆叠 band**（最高收益）：同时修 `32013R0575_EL p0` 的
   recital 交错，并大概率同源修掉 4 个 FR 新退化页。守卫：仅当 spanning 行覆盖整条谷带且宽度 ≳ 50 % 页宽（真通栏标题）才划行；
   或当一次 band cut 的两半各自还能 column-cut 成同 L/R 结构时，把父 region 当单 column region（整左 → 整右）。
2. **SECCI 标签/值表单检测**：命中"右栏多条短行与左栏共基线"时保单 region 共基线合并或行主序发射——修 `32008L0048_EL p21–26`、
   `32008L0048_BG p22/p24`（收益小，且是与 fitz 共享的表序问题）。
3. **D4 页眉行级去碎片剩余 247 页**（向 fitz 0 看齐；D4 已把 530 → 247）：`independent_run_gap` 等，D4 范围外。
4. **PMC order 0.9605 / PMC212689 0.749 目标仍未达**：阶段 3 未触及 PLoS 三栏、中部通栏图注的 float vs 行划分语义（属 V2/V3 决策）。

### D4（V4）49 页零丢失核实与复现资产

D4 相对 V1 只改 20 篇 / 49 页、0 纯置换（`ro34/compare-v4.json` 经复核 = `ro_compare.py digest-v1 digest-v4` 的逐字节输出）——
全部是"行不再被切开"（块数方向 eq 39 / merge 7 / split 3）。49 页**文本零丢失**：去空白字符多重集 **49/49** 页逐一相等；词多重集
**41/49** 相等，另 8 页仅因 D4 不再于词内插空格（如页眉 "JOURNAL OF CLIMATE" V1 "O F" → V4 "OF"、"P A R T II" → "PART II"），
字符多重集不变、无一字增删。核实用 `diag-v1/q2` 的多重集方法（`Counter(t.split())` 与 `Counter(''.join(t.split()))`）逐页比对
V1/V4 digest 的 `text` 投影。

复现资产（`/Volumes/ExternalSSD/tmp/ro34/`，不入库）：`summarize.py <tagA> [<tagB>]` 打印任意两 tag 的均值表与逐篇 Δ；
`compare-v1.json` / `compare-v3.json` / `compare-v4.json`（`ro_compare.py` 300 文档逐页差分）；`fr-header-{base,v1,v2,v3,v4,fitz}.json`
（FR 页眉指标）；`attribution-v1.md`（阶段 3 完整归因）；`stage3-spec.md` / `stage4-spec.md`（设计规格）；`diag-v1/`（归因脚本）；
各变体 wheel 在 `wheels-{base,v1,v2,v3,v4}/`。门禁在分支上全绿：`cargo fmt --check` / `clippy -D warnings` / `test --workspace`、
`pytest` 全量 1211 passed、`ruff`。

## 2026-09-10 连续双栏的横向 band 守卫（§0 #1.1）

基线：`93298af`（0.8.0 之后的文档提交，阅读序仍为 V4）。最终打分 tag：
`bandguard-v2-final`，资产均位于 `/Volumes/ExternalSSD/tmp/ro34/`；
`score-band.sh` 是修正旧工作树路径、指向当前 main checkout 的 `score.sh` 副本。

### 复现与修复

`32013R0575_EL p0` 的真实故障不在 `emit_column_cut` 的窄 spanning 行判断。
Rust 逐层 trace 表明：封面标题令全页 `find_column_cut` 失败，回退的
`split_y_bands` 一次切出所有空白带，包括正文 y=564–582 的共同段落空隙。
该空隙上下两段各自都具有合法、无 spanning 的双栏结构，却被分别发射，成为
左上 → 右上（含第 (1) 条续文与第 (2) 条）→ 左下（第 (1) 条开头）→ 右下。
只限制 spanning 行宽度无法处理这条回退路径。

`cut_lines` 现在先合并相邻且兼容的双栏正文 band，再递归发射。
`same_body_columns` 要求上下两段及其合集都存在无 spanning、无嵌套栏的双栏切分，
并且每条行在合集内仍归原来的左/右侧。每个候选栏还须至少有两行达到该栏宽度的
一半，以提供最小正文段落证据：一个短名称加一条宽地址虽可撑出宽 bbox，却不是连续正文。
标题、通栏图注及不兼容栏结构阻断合并；
允许保留列归属的轻微栏位偏移。只处理明确双栏，三栏嵌套语义保持原状。
成员归属用保序 iterator equality 线性核对，不使用逐行 `Vec::contains`。
没有翻转 `SPANNING_BANDS_PARTITION_ROWS`，也没有恢复被弃用的 stage 4；region 内仍按 `seq`。

新增端到端合成 PDF 测试（无需外部语料）：

- `layout_e2e_007`：5 行整宽标题阻止整页 column cut，正文共同段距仍须整左 → 整右。
  改动前 red 明确复现上下 band 交错；改动后 green，29 行完整、前 5 行标题保持原序。
- `layout_e2e_008`：短居中标题仍隔开上下双栏章节。
- `layout_e2e_009`：双栏 → 三栏转换仍保持章节上下顺序。
- `layout_e2e_010`：稀疏表单值栏不能跨下一条标签/值 band 合并；在初版守卫上 red，
  补正文行证据后 green。

原 `readorder_009–012`、`layout_e2e_006` 保持通过。独立代码与三语言实际输出审查通过：
DE 原先两次提前插入右栏正文，EL/PL 把右栏第 (1) 条续文和第 (2) 条置于左栏第 (1) 条之前；
三者现在均先读完整左栏，再读右栏。

### Corpus 验证口径

最终源码重新构建 extension 后重新运行 GT / FR / digest，未以旧 JSON 代替重打分。
`band-v2-final-build.json` 保存源码 SHA-256、extension fingerprint 与基线提交；
`band-born-before.json` / `band-born-v2-final.json` 验证 born 6 篇全文与改动前安装的 extension
逐字节相同。其余结果见 `gt-{pmc,born,eurlex}-bandguard-v2-final.json`、
`fr-header-bandguard-v2-final.json`、`compare-bandguard-v2-final.json`。

300 文档历史 digest manifest 中，299 篇可核对输入（每篇最多前 20 页，共 1886 页），只有
`32013R0575_DE/EL/PL` 各自 p0 改变，全部为既有 24 个块的纯置换；块文本多重集不变，
没有字符/词增删或块重分。剩余 `fixtures/typeset/typeset-lo-slide.pdf` 被历史 manifest
报 `SHA_MISMATCH`，不纳入有效比较；未修改 fixture 或冻结 manifest。
该文件不是 born 6 篇验收集的一员。

前 20 页 digest 不是全文保证：初版守卫的全文 GT 发现 `32008L0048_DE` order
0.9653 → 0.9652。用历史 V4 wheel 对同一输入逐页核对，定位到 p22 的 28 个表单块纯置换：
姓名/地址值被推到下一条商业登记标签之后，是真实语义回归，因此未接受初版结果。
加入上述正文行证据并补 `layout_e2e_010` 后，对 EUR-Lex **40 篇全部 3365 页**做同输入
SHA-256 校验与逐块比较（`band-eurlex-full-v4.json`、`band-eurlex-full-v2-compare.json`），
只剩 `32013R0575_DE/EL/PL p0` 三页各 24 块的正确纯置换；其它 3362 页完全相同，
包括 DE 表单 p22 恢复 V4。该保守证据不是通用表单识别：两条长值仍可满足条件，
SECCI 识别继续留在 §0 #1.2，不宣称本轮解决它。

FR 全部 records 与 V4 **逐条相同**：24 misplaced、247 fragmented、2493 detected header pages。
先前 §0 的 2492 是历史 base/V1 共有页 join 数；存档 `fr-header-v4.json` 的实际分母即 2493。
四个候选 FR 页没有本轮改善，不把这项双栏修复计作 D4 收益。

### 最终硬门槛结果（`bandguard-v2-final`）

| 指标 | V4 | 本轮最终 | 验收 |
|---|---:|---:|---|
| PMC 干净 7 篇 order | 0.9600 | 0.9600 | ≥ 0.9600 |
| PMC212689 order | 0.7456 | 0.7456 | ≥ 0.7456 |
| EUR-Lex 40 篇 lev | 0.9375 | 0.9377 | ≥ 0.9372 |
| EUR-Lex 40 篇 order | 0.9777 | 0.9779 | ≥ 0.9773 |
| born 6 篇 | 基线全文 | 逐字节相同 | bit-identical |
| FR misplaced / detected header pages | 24/2493 | 24/2493 | ≤ 24 |
| FR fragmented pages | 247 | 247 | 本轮未改善 |

EUR-Lex 40/40 篇评分、0 跳过，37 篇全部指标不变，3 篇提升、0 篇下降：
`32013R0575_EL` order 0.9922 → 0.9955、PL 0.9922 → 0.9947、DE 0.9889 → 0.9909。
`32008L0048_DE` 最终恢复 V4 的 order 0.9653。
最终完整评分的逐篇进度保存在 `gt-eurlex-bandguard-v2-final.log`；
用 `summarize.py v4 bandguard-v2-final` 可重汇总，但重新验收须先运行 `score-band.sh`。

### 门禁

最终 Rust 与 extension / Python / drift / artifacts 五个阶段全部通过。
完整门禁按两次互补 phase 调用运行，日志为 `band-v2-gate-rust.log` 与
`band-v2-gate-rest.log`，两者均以 `QUALITY GATE PASSED` 结束。
Rust 汇总 1903 passed / 1 ignored（172 个 test-result 段，含 doc tests）；
Python 1227 passed / 66 skipped；fmt、clippy `-D warnings`、cargo-deny、
ruff、mypy、drift guards 均通过，最终 wheel 和 sdist 安装后 smoke 均通过。
运行 PATH 优先 `.venv/bin:/Users/linhan/.cargo/bin`，以使用 pinned Rust 1.96.0，
避免 Homebrew Rust 1.90.0 抢先；`TMPDIR=/Volumes/ExternalSSD/tmp`。

最后补强 `layout_e2e_010` 的完整地址顺序断言后，该测试再次通过，extension phase
再次刷新输入 stamp（`band-v2-test-stamp.log`）；core `.so` SHA-256 与启动最终评分时
**逐字节相同**（`band-v2-scoring-core.json` / `band-v2-final-build.json`），
因此全文评分、最终源码及最终安装产物无版本歧义。

## 2026-09-10 SECCI label/value 行序（§0 #1.2，保守增量）

基线 `3faa62d`，即前一项 band guard 的最终 tag `bandguard-v2-final`；本轮最终 tag
`secci-final`。不以历史 V4 代替当前基线。证据仍存放在 `/Volumes/ExternalSSD/tmp/ro34/`。

### 真实根因与判据

目标 `32008L0048_EL` p21–26、BG p22/p24 的右栏是标签对应的字段说明或答案。
它们有重复的起始 baseline 对齐，但右值可能多行，也可能是空值、Yes/No、有效期。
EL p22 的真实 texttrace 显示左栏整体先画、右栏整体后画，因此把全页放回单 region
再按 `seq` 排序仍不能修复；反过来全局按物理行排序会破坏普通正文两栏。

`emit_column_cut` 现在在合法双栏的各个 spanning-row 内，尝试局部
`emit_label_value_rows`：

- 仅处理左向右水平文字；标题/通栏区的既有切分与 region 顺序不变。
- 右侧值 cell 按纵向空隙分组，每个起点须在 0.25 典型行高内匹配左侧 baseline；
  相邻起点至少相隔 1.8 行高，避免把普通连续正文行当字段。
- **至少两个 cell 以含文字的方括号字段说明开头**，只检查开头首对 `[...]` 内部。
  `"[1] ordinary prose"` 与 `"[] Agree"` 不构成说明；不匹配具体语言、姓名或 SECCI 字样。
  单靠“右栏短、稀疏、重复对齐”无法与正文短段落区分，因此不采用无括号的宽泛启发式。
- 用重复右值起点补充分割连续的左标签段，匹配与发射共用这些 cell 边界。
  发射完整左 cell → 完整右 cell → 下一行，未配值的可见左段仍保留。
  cell 内依旧使用既有 `seq`；没有恢复 stage 4，也没有把多行值逐物理行交织。

第一几何原型被负例否决：它把左四个长段、右四个同起点短段的普通正文当成表单。
纯密度上限又误拒 EL p23/p26 的多行值。最终使用字段说明作为结构证据，保留几何验证，
两类问题均有测试约束。

### 回归测试与已知边界

新增 4 个自构 PDF 端到端测试：

- `layout_e2e_011`：先画所有右值，仍须完整多行 label → value → 下一 label。
- `layout_e2e_012`：相同稀疏几何的普通正文、数字引用、空 checkbox 均保持整列序。
- `layout_e2e_013`：连续两行标签之间没有段落空隙，右值起点仍能建立正确 cell 边界。
- `layout_e2e_014`：多行值、可见空值行和同一已证实表单中的 Yes/No 保持 cell 行序。

独立代码审查及 DE p22/p23、EL p22/p26 的实页抽样通过：DE p22 的 Name、完整地址值
各随其对应标签，先于后续商业登记标签；跨行字段说明保持完整，字词未增删。

这是 **§0 净提升验收下的保守增量，不是 SECCI 全部问题已解决**：

- EL p22 上半个切区只有一个字段说明，仍保留原列序。
- EL p26 地址标签与之后的空值电话等连续行仍属于同一左 cell，地址值尚未紧跟单独地址标签。
- 无括号字段、无几何边界的紧接空值、任意 cell 内反向绘制行序均不在本轮推断范围。
  后续若细化空值 row 边界，须保留本轮及 #1.1 的正文/字段负例。

### 最终全文与字词验证

`secci-eurlex-baseline.json` 冻结当前基线 40 篇 **3365 页全部页面**的块结构和输入 SHA-256；
`secci_compare_full.py` 核对相同输入后输出 `secci-eurlex-final.json` 与
`secci-eurlex-final-compare.json`。全部25个变化页的字符和词多重集相等：
17页纯块置换、8页仅拆分原左标签块以对应独立值 cell，没有文本增删。
其余3340页完全相同，含 #1.1 已修的 `32013R0575_DE/EL/PL p0`。

变化均局限 `32008L0048` 附件表单，页码零基：

| 语言 | 变化页 |
|---|---|
| EL | 21, 22, 23, 24, 25, 26 |
| BG | 20, 21, 22, 23, 24, 25, 26 |
| PL | 20, 21, 22, 23, 24, 25, 26 |
| DE | 21, 22, 23, 25, 26 |

历史300文档 digest 每篇最多前20页，完全看不到本轮这些变化，不能代替全文验收。
历史 manifest 中 typeset-lo-slide.pdf 的 SHA mismatch 继续排除，fixture/manifest 未修改。

### 最终评分（`secci-final`）

| 指标 | `bandguard-v2-final` | 本轮最终 |
|---|---:|---:|
| PMC 干净7篇 order | 0.9600 | 0.9600 |
| PMC212689 order | 0.7456 | 0.7456 |
| EUR-Lex40篇 lev | 0.9377 | 0.9392 |
| EUR-Lex40篇 order | 0.9779 | 0.9794 |
| born6篇全文 | 基线 | 逐字节相同 |
| FR misplaced / detected header pages | 24/2493 | 24/2493 |
| FR fragmented pages | 247 | 247 |

EUR-Lex40/40篇评分、0跳过，4篇提升、36篇所有指标不变、0篇下降：

| `32008L0048` 语言 | order 前 → 后 | lev 前 → 后 |
|---|---|---|
| EL | 0.9600 → 0.9760 | 0.9495 → 0.9653 |
| BG | 0.9599 → 0.9756 | 0.9469 → 0.9624 |
| PL | 0.9569 → 0.9755 | 0.9458 → 0.9642 |
| DE | 0.9653 → 0.9761 | 0.9541 → 0.9648 |

PMC、born和FR的结果与当前基线逐项相同，全部原硬门槛通过；#1.1三语改善完整保留。
`gt-{pmc,born,eurlex}-secci-final.json` 是从最终extension实际生成的评分结果；
`gt-eurlex-secci-final.log` 保留40篇逐项进度。
可用 `summarize.py bandguard-v2-final secci-final` 重汇总这些结果。

### 门禁与产物一致性

五阶段门禁全部通过：`secci-gate-rust.log` 和 `secci-gate-rest.log` 均以
`QUALITY GATE PASSED` 结束。Rust 1907 passed / 1 ignored（172 个 test-result 段，含 doc tests），
Python 1227 passed / 66 skipped；fmt、clippy `-D warnings`、cargo-deny、ruff、mypy、
drift guards，以及最终 wheel/sdist 的隔离安装 smoke 均通过。

最终核心源码完成后通过 gate extension phase 重建，再启动唯一 `secci-final` 的
PMC / born / EUR-Lex GT、FR 和 digest。`secci-final-build.json` 保存基线 commit、
源码/测试 SHA-256、extension 输入 stamp 和 core `.so` SHA-256；评分期间未修改核心。
`secci-born-final.json` 与 `band-born-v2-final.json` 的6篇全文逐字节相同，
`fr-header-secci-final.json` 与上一基线完整 JSON 相同。

## 2026-09-10 — FR 孤立刊头的结构化合并

本轮从 `b0414f7`（SECCI 增量完成）继续 PRD §0 #1.3。真实样本为
`FR-2026-01-07.pdf` 零基 p62 / p67 / p88；刊名、斜线、卷期日期 baseline
均为 42pt、正文约 10pt，相邻实际间隙仅 1.622 / 1.620pt。页码另有 11pt
字号，不能用它代表整条刊头。最终三页均恢复完整刊名行，页码独立。

### 根因与最终边界

glyph / cluster / gutter / baseline trace 证明这些文字起初属于同一 baseline
cluster，首次错切在 `split_on_gutter`：原始 `Tf 1` 配合矩阵放大，候选谷
检测仍允许约 2pt 的细谷，0.8 倍谷宽的切割门槛使普通 1.62pt 词缝也被切。

直接将全页候选谷阈值改成设备字号被否决：12 页发生词切分变化，包括
01-07 p105 的 `co12nsistent` 和 01-14 p130 两条正文交织。通用同 baseline
小间隙保护也被否决：govdocs1-00039 p0 的 Institute 两行 cell 被邻列
AlphaMed 插断。进一步仅在顶部提前合并，仍因 header 形状反馈到 XY-cut，
在 15 页间接改变正文/页脚分组；01-14 p172 的 Temporary → Protected Status、
01-08 p142 的 deadlines → in administrative proceedings、01-12 p184 的
publication of the → proposed rule 等原本连续的句子被脚注/元数据插断。
这些都是被否决的诊断版本，不能当作最终成果或仅凭字词多重集接受。

最终保留所有原始 split lines 完成 region / XY-cut。glyph 阶段只规划可合并
刊头的来源集合和由原 glyph 经 `build_line` 重建的完整结构化 Line；待原始
分区结束，才替换相应 header 片段，不再改变正文分区输入。

资格保守限定为页面最顶端、严格同 baseline 的水平 run，用实际设备 bbox
确认所有其他 glyph 在其下方至少半个最大设备字号，不能把旋转文本的
cluster 代表值当顶部。刊头须连续桥接至少一个正文宽度候选谷，远端页码
跨越大空白不算；谷宽使用该 run 的中位设备字号，隔离留白仍取最大字号。
只取消实际间隙和候选谷宽均小于 0.4 倍设备字号的伪切割，baseline 差仍须
不超过 `1e-6` 设备点。两个不同 baseline 的重复窄间隙或贴谷右沿的重复
cell 起点保留旧切割，保护真实细栏和不等长表格；统计每谷一次、两行即停。
不修改 independent-run gap、baseline 聚类容差或既有上标重接。

替换按原 line seq 唯一消费；参与块若含非候选顶部 run 的正文 line 则跳过。
同顶部块中的独立页码保留为残余块。还必须比较实际匹配行与新 Line 的全部
非 synthetic `(Char.seq, char)` 多重集，防止规划之后的 fragment reattach
吸入其他来源、仅保留最小 seq 却在替换时丢字。缺失、重复或来源变化均拒绝
替换；只有正常空间推断产生的 synthetic spaces 可以重新生成。

### 回归与最终实页结果（`frheader-verified`）

新增 `layout_e2e_015–021`：等价 Tf10/Tm1、Tf1/Tm10、Tf100/Tm0.1，较大
独立页码，真实 4pt / 10pt 细栏，两行/八行重复栏证据，紧接多行表格 cell，
混合 baseline / 上标，三栏正文和脚注元数据的 bbox/全文/顺序合同，以及
reattach 后来源改变的防丢字。更新后的 015 对 `b0414f7` 源码再次验证 red；
018、019、021 也有对应错误实现的 red/green。020 是固定正文合同测试，
不单独复现旧 root 反馈；真实 15 页全页比较承担该回归验收。

FR 12 篇共 2551 页中 678 页仅顶部结构分组改变，全部字词多重集保持。
**所有 y0 > 60pt 的正文/页脚块，其 bbox、全文和相对顺序与 SECCI 基线逐项
相同**（不比较因 header 块数改变而重编号的 block number）。此前出问题的
实际跨栏续句也单独核对恢复。2493 个检测到刊头的页面：碎片 **247 → 82**，
misplaced **24 → 22**；保留 82 页未满足安全合并条件的碎片，不声称通解。
因一些原含页码的块拆成独立页码+完整刊名，mean band blocks 为 1.57，
不能只用平均块数判断完整刊头是否改善。

EUR-Lex 全 40 篇 / 3365 页同输入 SHA 的块结果全部相同，#1.1 三语言 p0
及 #1.2 SECCI 改善完整保留。历史 300 文档 digest（每篇最多前 20 页）也与
`secci-final` 相同：299 个有效输入 / 1886 页、0 变化；历史
`typeset-lo-slide.pdf` SHA mismatch 继续排除，未更改 fixture/manifest。

PMC 7 篇从最终 extension **真实重新评分**，所有指标与 SECCI 基线相同：
order 0.9600，PMC212689 order 0.7456。EUR-Lex / born 没有重复运行全套 GT：
实际调用 `run_gt.extract_pdfspine` 的 subprocess worker，以默认 text flags
提取全部页面并按 `\n` 拼接，40 + 6 篇评分输入逐字节相同，因此沿用已验证
的 `secci-final` 分数（EUR-Lex lev 0.9392 / order 0.9794；born 6 篇全文相同）。
EUR-Lex 旧评分文本由冻结 blocks 经未改的 `to_text` / `to_blocks` 共同
`block_text` 规则还原；born 使用冻结全文。评分代码与 serializer 均与
`b0414f7` 逐字节一致。GT manifest 为未跟踪生成资产，没有虚构历史 hash：
记录当前 SHA、两文件早于原评分的 9 月 5 日 mtime/ctime，并逐篇核对基线
GT 长度；未改 GT。`gt-reuse-frheader-verified.json` 明确注明不是新 GT 评分。

### 产物与复现证据

最终 extension 的输入 fingerprint、源码/测试及 core SHA 保存在
`frheader-verified-build.json`。本轮核心完成后的唯一有效标签是
`frheader-verified`；前述 `frscale-*`、`frlocal-*`、`frtop-*` 均为诊断版本。
最终 FR 全文抽取、比较及 JSON 写入耗时 7.968 秒，期间有并行验证；没有
严格旧版性能基线，不据此宣称性能提升。

全部证据位于 `/Volumes/ExternalSSD/tmp/ro34/`：

- `fr-full-secci-baseline.json` / `fr-full-frheader-verified.json`、
  `frheader-verified-body-equality.json`、`fr-header-frheader-verified.json`；
- `secci-eurlex-final.json` / `frheader-verified-eurlex.json`、
  `frheader-verified-eurlex-compare.json`（0 变化）；
- `gt-pmc-frheader-verified.json`（新评分）、`gt-reuse-frheader-verified.json`、
  `frheader-verified-score-input-records.json`（46 篇实际 worker 输入 hash）；
- `frheader-verified-gt-provenance-final.log` 为修正未跟踪 manifest 核验后完整
  成功的报告，早期同名近似日志中的 git-show / record-id 错误不算通过；
- `compare-frheader-verified.json`、`digest-frheader-verified`；
- `frheader-verified-gate-rust.log` / `frheader-verified-gate-rest.log`。

最终五阶段门禁全部通过：Rust 1914 passed / 1 ignored（172 个 test-result
段，含 doc tests），Python 1227 passed / 66 skipped；fmt、clippy
`-D warnings`、cargo-deny、ruff、mypy、drift guards，以及 wheel/sdist 隔离
安装 smoke 均通过。门禁复用与评分相同的 extension 输入 fingerprint
`618cccafdd0eb40f208b7a14000fb41b792a59cb15ac122af62a2bad69fa57ae`。

## 2026-09-10 — PMC 图注与首字下沉（§0 #1.4）

基线为整合 JPEG / OCG / 文档后的 `9223553`。最终产物标签 **`pmc14-final`**，
与此前的 `pmc14-*-proto*` 诊断版本分开；没有恢复 stage 4 或改全局栏序。

### 两个独立根因与最小修复

PMC212689 的剩余差距集中在零基 p0 / p3。先前人工反事实仅用于归因，
不是修复成绩：p0 恢复大写 C 所在正文、p3 将 Figure 2 的四块说明整体移到
页末，组合预计 order 0.7495；移动 p0 的单栏 Figure 1 没有收益。

p3 的真实图像 bbox 为 (54, 447.63316)–(380.3998, 692.433)，跨左、中两栏，
右栏仍有正文。原 DOI / 图题 / 两行说明 / 尾行分别为块 3、4、7、9，夹在
左右正文中。现在在 **原 XY-cut 与 block grouping 完成后**，只对有旁侧正文、
宽度超过普通行中位宽 1.5 倍的图像查找近邻编号粗体标题，再沿一致的小字号
说明风格归组。通用 `label: identifier` 形态且紧凑的一行标识可归组，不特判
DOI / Figure 文本或样本坐标。短尾行后的同风格近邻、跨图宽混合块或不明确
段落间隔会拒绝整个移动，不能只搬前半；没有固定 10 行截断。独立页脚风格
或同 baseline 的远端页脚提供停止边界。原 block / line / span / char 整体
唯一消费，其他块相对顺序不变。它是保守的单段图注规则，不是通用多段图注、
表格、公式或所有浮动对象语义推断。

实际 p3 新顺序严格对应旧块号：
`[0,1,2,5,6,8,10,11,12,13,14,15,16,17,18,19,3,4,7,9]`。
所有块 bbox 和全文原样保留。旧页脚仍位于中栏正文与右栏正文之间，因此
不能声称 “Kenyan Agricultural Research” 与 “Institute to overcome …”
在未经页脚处理的原始全文中已字面相邻；本项移除了四块图注的插入。

p0 的 42.33319pt C 原 baseline 190.052；正文三行 baseline 为
168.052 / 179.052 / 190.052，字号 9pt。C 的大 baseline 容差把后两行桥接，
后续按 x 排列交织成 `Cedaormlieesstt…`。修复先识别孤立大字旁三至四条真正
绕排行首，在 baseline 聚类时隔离原 glyph，完成普通行拆分后将它附回最上行。
大小使用设备字号；左右邻接的大字、多字标题、非水平文字不进入此路径，
支持行不能只是整宽行中恰好落到右沿的内部字符。原字形来源、bbox、矩阵、
seq 与显式空格都保留；C + `orn` 恢复 `Corn`，A + 显式空格仍是独立单词。
具有完全相同绕排几何的孤立数学字母仍有语义歧义，不声称公式识别。

### 最终验收与范围

PMC 7 篇从最终 extension **重新运行真实 GT 评分**：order **0.9600 → 0.9605**；
PMC212689 **0.7456 → 0.7495**，lev 0.7003 → 0.7054，F1 0.9393 → 0.9411。
其余六篇所有评分指标不变。目标文档只有 p0 / p3 改变，其他三页完整块/文字
相同；两页非空白字符多重集均保持，p0 的字词切分恢复因此不应要求旧错误
word multiset 相同。p3 是完整块纯置换，字词与 bbox 全保留。

FR 12 篇 / **2551 页完整 blocks（含全文、bbox、顺序和编号）全部相同**，
保留 #1.3 的 82 碎片 / 22 misplaced（2493 个检测到刊头的页面）。
EUR-Lex **40 篇 / 3365 页全部 blocks 相同**，包括前 20 页之外的 SECCI 页。
另真实调用 `run_gt.extract_pdfspine` worker 核对 EUR 40 + born 6 篇默认 text
flags 与换行拼接后的评分输入 SHA，逐字节相同，沿用 EUR lev **0.9392** /
order **0.9794** 与 born 全文位同证据，**未重新运行 EUR 全套 GT 评分**。
评分源代码 / serializer 与原基线一致；未跟踪 manifest 的现 SHA、历史评分前
mtime/ctime、逐篇 GT 长度口径沿用 #1.3 的透明核验方式，未改 GT 资产。

历史 300 文档 digest 每篇最多前 20 页：299 个有效输入 / 1886 页，仅
`govdocs1-00067.pdf p0` 改变，恢复同根因下沉 R 的三行 “Russia, formerly … /
largest grain importers … / second-largest meat importer …”。其余页面不变。
此 digest **不包含目标 PMC212689**，目标另做完整 5 页与 PMC 7 篇评分；
也不能将 1886 页范围泛称 300 文档全文。历史 `typeset-lo-slide.pdf` SHA
mismatch 继续排除，未改冻结 manifest 或 fixture。

### 证据与门禁

证据位于 `/Volumes/ExternalSSD/tmp/ro34/`：

- `pmc14-current-baseline.json` / `pmc14-final-target.json` / `pmc14-final-target-compare.json`；
- `gt-pmc-pmc14-final.json`（真实新评分）、`pmc14-final-eurlex-compare.json`（零变化）；
- `fr-full-pmc14-final.json` / `fr-full-pmc14-final-compare.json`（零变化）；
- `gt-reuse-pmc14-final.json` / `pmc14-final-score-input-records.json`（46 篇实际 worker 输入）；
- `digest-pmc14-final` / `compare-pmc14-final.json`；
- `pmc14-final-build.json`、`pmc14-final-extension.log`、`pmc14-final-gate-{rust,rest}.log`。

回归测试 `layout_e2e_022` 使用真实 Image XObject，验证整组图注与同/异字体页脚；
`023` 红绿验证三行首字下沉及显式空格；`024` 保留 AB 大标题；`025` 红绿验证
紧邻同风格不明确段落时整页原 text-block bbox / lines 完全相同。
合成 022 不声称单独重现真实 p3 的所有 XY-cut 交织，实页四块纯置换是相应
验收证据。扩展最终输入 fingerprint 为
`a829471b0121f7a990176e61304d6d7150f3e8e7f737eed61ff2a7d23d318df5`。

最终五阶段门禁全过：Rust **1928 passed / 1 ignored**（172 个 test-result 段），
Python **1227 passed / 66 skipped**；fmt、clippy `-D warnings`、cargo-deny、
ruff、mypy、drift guards 与 wheel/sdist 隔离安装 smoke 全通过。门禁完成后
复核源码、测试和实际评分 `_core` SHA 均与 `pmc14-final-build.json` 相同。

## 2026-11-03 版面模型分区 + XY-cut 排区（to_markdown reading_order）

语料 24 页中文复杂版面（吉利 2024 年报 8 页双栏、吉利 2025 ESG 8 页三栏/卡片/侧栏、友邦 2023 披露 8 页单栏多级标题），人工对照 PNG 判定"标题紧跟本节正文、正文不被别栏打断"。

| 方法 | 正确/部分错/错 | 方法 | 正确/部分错/错 |
|---|---|---|---|
| A coords | 8/2/14 | E 分区+XY-cut（orphan 参与） | 21/2/1 |
| B engine | 18/1/5 | F 分区+模型 read_order | 19/3/2 |
| C 模型块序 | 17/5/2 | **G 分区+XY-cut+orphan 挂靠** | **21/3/0** |
| D 引擎序+模型标题 | 18/1/5 | | |

G 即 `reading_order="layout"`（`_markdown_layout` `strategy="regions"`）：(1) 行中心落入的最小块即归属，最小块为 `abandon` 则丢行，不做就近归入；(2) 有行的分区按 bbox 递归 XY-cut 排序（`_onnx.reading_order_boxes`），不用模型 read_order；(3) 区内行保持引擎顺序，title 区不与相邻块拼接；(4) 不落入任何块的行按引擎块内连续段成伪块，挂在引擎顺序前一个已归入行所属分区之后（无前驱放页首）。标题层级字号规则优先，模型兜底（`doc_title`→1，`paragraph_title`→粗体级），召回约 65% → 约 97%。实现与 G 参考脚本在 24 页上去标记全文逐字一致（关表格、全文档字号表时 23/24 标题集合一致，差的一页是区内按引擎块渲染使粗体规则多判 2 个标题）。

仍未解决：esg25-p65 侧边竖排标签与正文之间有空列，XY-cut 先切列把 3 个标签堆在一起（只有模型 read_order 能排对）；模型漏判的行标签（esg25-p165 一类）靠 orphan 挂靠和粗体规则兜住，标签被模型完全吞进别的块时仍会错。耗时：`find_layout` 约 0.25 s/页（CPU、Apple Silicon、含 800px 渲染，首次加载 session 约 1.8 s），`to_markdown` 整页约 0.25 s。
