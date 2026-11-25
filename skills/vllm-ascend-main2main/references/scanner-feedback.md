# 扫描器反馈归档

每次扫描或复用报告后，由 agent 结合源码核对候选。之后实施适配、复核代码或评审意见、归因 CI 失败时，回看当时的扫描报告。发现有证据的分类、定位、解释偏差或漏报，当场归档。保留原报告；单纯 unresolved、未运行用例、环境故障和未经核实的意见留在本次任务记录。

1. 读取原扫描的实际引擎版本/SHA、old/new、Ascend 基线、scenario 和 profile。漏报须证明属于所扫区间和范围，并说明查了哪份原报告。缓存命中仍使用原扫描身份；在已修复代码上观察到的结果要注明修复提交。
2. 先在同一版本目录按符号、原因、finding ID 查重。沿用已有 case_id；新案例用稳定的小写英文短名，可直接使用 finding ID。每条观察写一个 UTF-8 JSON，字段如下。区分已证实的输出偏差和对引擎内部原因的推测。
3. 从接口分析 Skill 目录执行 `python scripts/record_scanner_feedback.py <观察.json>`。默认归入 `$CODEX_HOME/scanner-feedback`（未设时为 `~/.codex/scanner-feedback`），与升级工作区无关。可设置 `MAIN2MAIN_FEEDBACK_ROOT` 为共享技能仓库 checkout 下的绝对路径 `scanner-feedback`。脚本输出最终路径。相同内容重复执行只保留一份；不同阶段或证据追加到同一案例目录。只写已发现的偏差。
4. 在升级复核摘要中列出归档路径及归档/待同步状态。有共享仓库写权限及发布授权时，将新增案例文件同步至 `zhao-stack/vllm-daily-quality-v3/scanner-feedback/<版本>/<case_id>/`，保留其他人的记录并回读核对。无写权限或网络不可用时保存在本机统一目录，明确待同步的文件。对外仅共享可公开的源码、PR/CI 引用和必要摘录。

| 字段 | 填写内容 |
|---|---|
| case_id, symbol | 稳定案例标识、涉及的类/函数及调用点 |
| engine_version, engine_sha, old_sha, new_sha, ascend_sha, scenario, profile | 固定输入，SHA 使用完整值。使用外部源时附 external_sources 映射 |
| stage | scan-review、implementation、review 或 ci |
| kind | false_positive、false_negative、incorrect_evidence 或 analysis_gap（有证据可进一步解析） |
| actual, expected | 脚本实际描述/缺失项，以及期望的分类或证据 |
| reason, reason_status | 为什么不准确；引擎原因标 verified、hypothesis 或 unknown |
| evidence | 非空引用列表。关联原报告/候选 ID 或可复跑输入、固定上下游源码、相关 PR/CI 和复核结果 |

后续优化 agent 读取目标版本目录，按原输入复现，增加真阳性对照，再比较修改前后的分类。历史版本的案例保留原版本，复现后另归档到实测版本。
