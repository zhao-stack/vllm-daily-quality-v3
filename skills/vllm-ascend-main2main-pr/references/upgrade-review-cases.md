# Main2Main 适配指南与评审案例

从 [SKILL.md 的问题分流](../SKILL.md) 选择需要的一节。先对照本次升级的 upstream old/new、支持的 release 和下游实际入口，再使用相应做法。下面的符号和版本用于说明判断过程，具体参数、默认值、路由顺序由本次源码决定。

除临时参数打包反例外，案例快照来自 [vLLM Ascend #21469](https://github.com/vllm-project/vllm-ascend/pull/21469) 的 `0a1b31c84`。该快照的 main pin 为 `ba15685ab → c410543d9`，release 为 `v0.33.0`。早期机器人评审针对 `278af6659c`，当时目标 pin 为 `feb4cb019`。 [提交列表](https://github.com/vllm-project/vllm-ascend/pull/21469/commits) · [pin 提交](https://github.com/vllm-project/vllm-ascend/commit/3248826b887345915a47dc005df5ecf00bf2ac37)

<a id="signature"></a>

## 上游调用签名变了

- **遇到什么。** 上游给 Ascend 替换的方法增加、移动或删除参数，旧实现出现参数绑定失败，或参数绑定成功但语义错位。
- **先查哪里。** 对照两版定义和实际调用，包括关键字调用及注册点。确认新参数是布局信息、运行模式还是调用约定，并跟踪双版输入是否能无损传给同一实现。
- **这样改。** 如果两条线路能共享核心实现，核心函数直接声明 main 的签名。release 仍走旧签名时，在 release 分支定义旧入口，用具名参数显式转换。DFlash 的原桥接靠 `args[:18]`、`args[19:]` 或弹出 `block_stride`。修订后显式声明 `block_size, block_stride, cp_rank`，release wrapper 传 `block_stride=None`。这里可以传 `None`，因为 Ascend 的块表已包含展开后的 kernel-page ID，仍用相应的 kernel block size。
- **换个场景。** 两个受支持版本都已使用新签名时，直接迁移共享实现和调用者。新参数若真正控制 Ascend 的数据布局，先实现该语义。旧输入无法无损转换时，保留确有行为差异的版本实现或明确暴露不支持的组合。
- **怎么验。** 从真实注册入口分别走 main/release，检查参数绑定和输出。DFlash 还要验证有 stride 的 slot mapping 及 Ascend 对应块大小。 [DFlash 评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4612013244) · [修改](https://github.com/vllm-project/vllm-ascend/commit/3c19b1ef912b6f5e6032dd81a6084c75c89b8da6)

<a id="imports"></a>

## 符号迁移、删除，或主线已经有原生实现

- **遇到什么。** 一个版本模块导入失败，或旧 Ascend override 在 main 只调用 `super()`。
- **先查哪里。** 查两条线路的符号定义、真实导入者和调用者。模组迁移还要核对常量值、类型及协议。要删 override 时，对照方法解析顺序和输入表示，确认父类能直接满足 Ascend 的行为。
- **这样改。** 协议等运行时依赖按 `vllm_version_is` 显式导入各线路原生符号。仅 release 有校验函数时，同时守住导入点和调用点。静态检查只有一个版本源码可用时，先复现具体错误，再将 `type: ignore[具体错误码]` 限制在该行。Kimi K3.1 的字典版 `is_dsa_layer` 仅在 release 定义，main 直接继承上游实现。
- **换个场景。** 如果两个版本都能从同一路径导入同一契约，就保留公共导入。若 main 父类仍缺 Ascend 必需的行为，保留只补该差异的 override。纯类型依赖仍可使用 `TYPE_CHECKING`，运行时版本选择走版本判断。
- **怎么验。** 分别加载两版的真实模块并执行调用，确认选中了正确符号、未导入对方独占模块、真实导入失败能正常暴露。ACL 现有捕获 UT 检查 release 校验调用一次、main 零次，并保留原 capture 断言。 [Mooncake 导入](https://github.com/vllm-project/vllm-ascend/commit/1d3828abc33484d5c326b6e7465928b83a31869f) · [采样测试导入](https://github.com/vllm-project/vllm-ascend/commit/0746015fff7b9c6c543d0115c71f6b03ac7ec581) · [ACL 修改](https://github.com/vllm-project/vllm-ascend/commit/a2f160d92377eb379d0434c3689c0e66517b4259) · [Kimi DSA 评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4611903969)

<a id="call-sites"></a>

## 多处使用同类 API，但结果的用途不同

- **遇到什么。** 同一个上游 API 变化影响多处，拟新建一个全局 helper，或给已有 helper 塞入多个行为开关。
- **先查哪里。** 列出每个调用者的输入、结果用途和副作用。对配置哈希，要查缓存和失效行为是否影响键的稳定性。
- **这样改。** 差异简单且各处语义不同，就在实际调用点保留语义。#21469 删除全局 `get_config_hash`，release 使用 `compute_hash()`，main 的 EPLB 使用 `hash_config_cached`，Mooncake namespace 用非缓存 `hash_config`。
- **换个场景。** 如果多处确实共享同一个契约，例如同一协议转换和错误行为，优先复用已有 helper。是否共用取决于契约是否一致，而非调用数量。
- **怎么验。** 从各调用点检查最终键及依赖的行为，例如缓存调用次数、配置变化后的失效或 namespace 输入。测试选择实际受影响的行为。 [哈希评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4611698255) · [修改](https://github.com/vllm-project/vllm-ascend/commit/6995e0b3c11c89c6f682222deaf8edb53543f501)

<a id="temporary-argument-packing"></a>

## 反例：为临时版本兼容打包共有参数

[#23156](https://github.com/vllm-project/vllm-ascend/pull/23156) 的 DFlash、DSpark 和 TargetDependentAR 都有 `set_attn()` 兼容逻辑。main 需要 `kernel_block_sizes`，v0.34.0 的父类调用只接收前五个参数。原写法为共用这五个参数引入了 `attn_args` 元组。即使已经显式使用 `vllm_version_is`，退出 v0.34.0 支持时只删旧分支，仍会留下这层参数打包。

```python
# 反例
attn_args = (model_state, kv_cache_config, block_tables, target_input_buffers, target_attn_groups)
if vllm_version_is("0.34.0"):
    super().set_attn(*attn_args)
else:
    assert kernel_block_sizes is not None, "kernel_block_sizes is required by vLLM main"
    super().set_attn(*attn_args, kernel_block_sizes)

# 保留共有参数的普通传法，只控制新增参数是否传入
assert kernel_block_sizes is not None or vllm_version_is("0.34.0"), (
    "kernel_block_sizes is required by vLLM main"
)
super().set_attn(
    model_state,
    kv_cache_config,
    block_tables,
    target_input_buffers,
    target_attn_groups,
    **({} if vllm_version_is("0.34.0") else {"kernel_block_sizes": kernel_block_sizes}),
)
```

- **下次怎么删。** 例如 release 升到 v0.35.0 后，先核对它与当前 main 的 `set_attn()` 签名。若两版都接收 `kernel_block_sizes`，把条件展开换成直接传 `kernel_block_sizes=kernel_block_sizes`，按两版契约收紧入口和校验，清理仅用于 v0.34.0 的测试分支。版本号更新时逐处确认旧分支还是否有用。
- **校验按行为保留。** 案例保留 main 对 `kernel_block_sizes` 的检查，避免 `None` 触发按草稿层重新推导块大小的路径。语义一致、确有复用价值的转换仍可使用 helper。 [三处实际修改](https://github.com/vllm-project/vllm-ascend/pull/23156/commits/b9735a82a6548f1b0270451621f240f718bc08b8)

<a id="ownership"></a>

## 共享输出、数据布局或路由顺序变了

按变化的层次查调用链。一处失败可能需要跨文件查证，只有受影响的节点需要修改。

| 查到什么 | 怎么改 | 怎么验 |
|---|---|---|
| **共享输出变了。** 搜 helper 的直接引用、导入别名、注册点和 copied/patch 实现。核对谁构造数据、谁消费、谁更新状态。 | `make_cached_request_data` 只返回 `CachedRequestData` 后，DyntraLB、Recompute 和 `patch/platform` 下的 Balance 都要改调用。统计仍由对应调度器构造，Balance 保留 release 的 encoder 统计。 | 两版各走受影响的调度器，检查参数绑定、输出字段、日志和 profiler 开关、共享对象、状态更新和异常。 |
| **布局职责变了。** 沿 producer → 同一份数据 → consumer 验证各版计算和 shape，定位是否有重复或缺失的转换。 | Kimi PCP 上游移交 padding 后，main 由 merged layer 负责一次，release 保留调用方追加。若两段 padding 作用于不同区域，分别按真实布局处理。 | 经实际 PCP 初始化路径验证零和非零 padding、投影大小和实际使用的两个权重 loader。Kimi 缓存类问题还应检查页对齐和几何约束。 |
| **谓词匹配重叠。** 用同一组真实配置执行上下游谓词，追踪通用入口和设备专用入口。 | MTP 的通用谓词也能匹配特殊配置时，按原生契约先选 Gemma4 和 multi-module，再到 generic，同时验证 310P 的硬件选路。独立设备有自己的必要分流时，保留经证据确认的设备行为。 | 用能同时命中多个谓词的输入断言最终实现，以及普通输入仍能命中原路径。用上游真实谓词，覆盖相关模块数和 draft 步数。 |

[Balance 漏改修复](https://github.com/vllm-project/vllm-ascend/commit/33a9e16821258f472830c21cb089b0b0c4df1e7c) · [release 统计评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4608686571) · [PCP 评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4596982548) · [PCP 修复](https://github.com/vllm-project/vllm-ascend/commit/8228a848a016775ca09ed4e0fc30c0837a373a8d) · [MTP 路由评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4612464626) · [MTP 修改](https://github.com/vllm-project/vllm-ascend/commit/0a1b31c84f93aa7ff8425c207667dc9d9722cb8d)

<a id="tests-and-cleanup"></a>

## 测试失败、方案撤回或旧版本退出

- **只有测试失败。** 对照运行时真实对象及初始化路径，确认缺失字段确实由该线路正常创建后，再补 fixture 并保持原断言。真实入口也失败时，修实现，保留能复现缺陷的行为验证。现有用例无法到达关键路径，可增加定向测试，例如走真实 Kimi PCP 投影初始化。单纯检查代码结构与当前写法一致的 AST 用例，对运行语义问题优先改用行为验证。 [AST 用例撤回](https://github.com/vllm-project/vllm-ascend/commit/9db8ff3812321a8e51a189b41fee68128584afb1) · [PCP 行为测试](https://github.com/vllm-project/vllm-ascend/commit/8228a848a016775ca09ed4e0fc30c0837a373a8d)
- **撤回本 PR 的方案。** 找到引入提交，对照 base 和最终 diff，清理该方案专用的测试、mock、文档和 helper，保留 base 行为及其他仍有效的适配。#21469 撤销 async KV 启动限制时移除了配套文档和 mock，并恢复原有 SWA 检查。调度器专项测试的撤回同样针对本 PR 新文件。 [移除 guard](https://github.com/vllm-project/vllm-ascend/commit/54a6846cac7a3c0ff19b86e62b1fb722a1ed8367) · [恢复 SWA 检查](https://github.com/vllm-project/vllm-ascend/commit/44ff522d330038c9b4ed87fdc3c08e7ebc351fcc) · [调度器用例撤回](https://github.com/vllm-project/vllm-ascend/commit/159eb79ae39691b0e166f00fb45d2604e41fbba5)
- **旧版入口仍对外暴露。** 兼容性参数在版本判断外时，在入口注明退出条件及需要一起处理的参数消费点。升级 tag 时按当前支持范围选择保留或移除。旧 drafter 参数随退出 `v0.33.0` 支持一起清理。未来按上游解析结果映射 speculator 也在相关入口留跟进说明。 [CLI 评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4611486755) · [CLI 修改](https://github.com/vllm-project/vllm-ascend/commit/ed4447f021f5121872c986d41b89443d09a846a9) · [speculator 跟进评审](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4612554080)

<a id="review-evidence"></a>

## 按当前 head 处理评审

- **反馈指出了一个具体错误。** 先用评论原始 SHA 定位，再核查当前 head 的受影响路径。已补齐时记录当前代码位置和待跑的验证。Gemini 提出的五处 `vllm_version_is` 导入，在案例 head 都已存在，其中两条线程仍显示未解决、未过期。若建议加默认值，先查真实配置能否到达该分支，以及默认值是否属于该版本契约。按证据决定适配。 [早期 HCCL 评论](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4523779502) · [案例 head 源码](https://github.com/vllm-project/vllm-ascend/blob/0a1b31c84f93aa7ff8425c207667dc9d9722cb8d/vllm_ascend/distributed/weight_transfer/hccl_engine.py#L43) · [默认值建议](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4523779610)
- **反馈只是在请求确认。** 查清问题指向的契约和待验证条件，再决定改动。Kimi 缓存评审在问 `return None` 是否会按 Ascend 所需的方式对齐。先查上游把 `None` 当作回到原生按页对齐的约定，再用真实几何用例验证，分别记录源码证据、硬件验证和 owner 确认状态。 [布局询问](https://github.com/vllm-project/vllm-ascend/pull/21469#discussion_r4611962052) · [布局适配提交](https://github.com/vllm-project/vllm-ascend/commit/fdf07a695d3e0001100cb136be2bc55ed9fbc705)
