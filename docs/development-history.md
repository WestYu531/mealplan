> Archived README before the December 6, 2026 documentation cleanup. This is historical development evidence, not the current setup guide. Old provider settings, counts and milestone status may be superseded. Start with the [current README](../README.md).

# MealPlan — 饮食规划与备餐 Agent

**UI 1–3 integrated on West:** navigation/layout, readable plans, photo banner and welcome card are merged in PR order #11 → #12 → #13. [Merge history, 650-test acceptance and rollback](../docs/ui3-merge-and-rollback.md). Static assets are included in Docker packaging; existing deployments need an app-image rebuild and Streamlit restart. The running teammate endpoint was not modified.

**Conversational planning update:** [behavior, acceptance evidence and rollback](../docs/conversational-dialogue-improvement.md). Pantry names can be saved before weighing; measured planning asks only for missing details. Simple-language edits retain context, day choices use buttons, new stock is optional by default, and conflicting saved restrictions require an explicit choice. The teammate's running deployment has not been updated by this change.

**M5 deployment preparation:** [status and remaining acceptance](../deploy/PREPARATION.md), [GCP deployment runbook](../deploy/README.md), [Docker deployment](../deploy/DOCKER.md), and [checksum-pinned data checklist](../deploy/data-manifest.json). Docker packages the app and self-hosted model separately for Linux/NVIDIA; data, weights and sessions stay outside images. Configuration and preparation checks have passed; GPU/Linux installation and external access still require an explicitly started VM. No paid VM is started by the preparation scripts.

For a macOS interactive trial, run `.venv-langgraph/bin/python scripts/local_services.py open`.
This starts loopback-only model/web jobs through the current macOS GUI session's
launchd, independently of a temporary command session. It does not install a login
item. Use `scripts/local_services.py status` or `scripts/local_services.py stop`
with the same Python environment to inspect or stop them. The jobs end on logout
or reboot; foreground server commands below remain available on other platforms.

Current native-model migration: M1/M2 are complete; [M3 evidence answers](../docs/self-hosted-model-m3.md) adds local extractive RAG with validated passage citations in recipe exploration and saved lunch plans. Independent native-model evaluation and final deployment remain separate milestones.

[M4 original evaluation and reproduction](../docs/self-hosted-model-m4.md) preserves the first-pass findings. [M4 remediation](../docs/self-hosted-model-m4-remediation.md) records scope/presence-rule and empty-search fixes, new-wording results and remaining evaluation limits; it does not replace failed first-pass scores.

**2026-12-05 自部署模型 M2：**普通聊天、英文规划和五日备餐均已接入自己运行的 Qwen3-8B/Ollama，运行时不再选择 Gemini，也不会在故障时转用云端模型。已完成真实页面操作、数据算术核对与断连恢复验收；具体开发检查、缓存回放和独立评估的区别见 [M2 验收报告与启动方法](../docs/self-hosted-model-m2.md)。十万条数据和现有计算工具保留，完整的本地模型 RAG 回答与片段引用仍属于 M3。

**2026-12-05 自部署模型 M1：**已安装并验证项目内的 Qwen3-8B（Q4_K_M）与 Ollama 本地服务。原 Gemini 大输出协议直接迁移未通过；小协议探针在开发回归与六条新措辞检查中通过，仍需 M2 扩展全部控制并接入应用。老师要求运行时 LLM 由小组自行部署；M1 提交时网页仍使用原有 Google 配置；当前状态以以上 M2 记录为准。安装、实测限制与新的 M1–M5 迁移路线见 [自部署模型 M1](../docs/self-hosted-model-m1.md)。下面旧版验收记录不能当作本地模型的评估结果。

**本轮两个工作包（2026-12-04）：**已修正菜型、食材归属和残缺做法检查，并将已有审核配方作为明确标注的补充；十万条原始库不变，83,395 条通过最新来源规则筛查。新 24 题首轮 P@5 为 73.3%，修复后同题回归为 75.0%，两者分开报告；494 项测试通过。本轮无新增 Google 调用；新环境复现与部署按用户安排暂停。见 [质量与评估交付记录](../docs/two-quality-work-packages.md)。

**2026-12-04 匹配质量改进：**已增加原始做法与食材一致性筛查、食材规格/做法条件检查、联合召回与完整问题排序、最终菜单来源校验，以及营养单位防猜测检查。十万条原始数据保留，其中 85,667 条通过本轮来源规则筛查、46,388 条为主菜候选。最新 8 题专项 P@5 为 80%，样本不足以证明整体达到 80%；此前未达标及回退结果全部保留。详见 [完整改进与验收报告](../docs/source-quality-and-relevance-v3.md)。

**2026-12-03 数据交付：**已完成 100,000 条独立来源菜谱的标准化数据包、质量报告及全量复现验证，见 [正式数据交付说明](../docs/data-delivery-current.md)。十万条数据已接入新午餐规划和四种检索；五日备餐仍使用单独审核的 50 道配方库。接入、重建和验收方式见 [十万条运行时接入](../docs/runtime-100k-integration.md)。数据包、冻结标注及测试产物不随源码上传，复现者需要另行取得数据包并遵守来源数据的使用条款。

**2026-12-03 产品验收：**第二部分已通过代表性真实模型操作及异常恢复验收，包括营养目标、追加食材、单日换菜、五日备餐与保存恢复；见 [完整产品验收记录](../docs/product-acceptance-part2.md)。已完成多轮 AI 辅助效果评估；更广泛的人工复核、部署和最终报告仍待完成。

**2026-12-03 独立测试：**新增冻结测试集已完成 40 次真实模型测试与 128 次检索对比；严格整例通过 37/40，原始失败结果保留。自动食材概念评分显示食材匹配基线优于当前向量/混合方案，人工语义盲审尚待完成。详见 [评估方法与结果](../docs/independent-evaluation-v1.md)。

CS 6120 Natural Language Processing 四人课程项目。

通过对话了解用户的食材库存、饮食偏好、营养目标和时间安排，检索真实食谱，生成可修改的多日饮食与备餐计划。

> 当前状态：已完成数据清洗、食材检索、多日午餐候选计划、单日换菜、购物清单重算、自然语言对话和本地网页。运行时使用小组自己运行的 Qwen3-8B/Ollama 理解需求，本地工具生成和修改菜单；不再使用 Gemini。GCP 与 Docker 部署文件已准备，尚未完成云端 GPU 实测或公网部署。

安装十万条运行索引后，新数量规划从全库筛选候选，按项目份量估算营养；未安装时仍可使用以下小库演示。原审核计算库有 **50 道英文西餐**：36 道主菜、14 道蔬菜配菜，另有 7 个基础主食组件，共关联 60 种 USDA 食材。原有主菜覆盖鸡、猪、牛、羊、鸭、鱼和虾。支持单人 1–3 天午餐、蛋白质类别筛选、份量与营养目标、库存预留、采购克数、单日换菜、保存恢复和导出。新计划默认按项目组件规则搭配主菜、主食和蔬菜，合并计算整餐营养和购物量，并支持单独替换添加的主食或配菜；配菜不会单独当作午餐。原中文 40 道数据及旧版 10 道原型库保留，旧计划继续使用其原始数据版本。

这是带来源、明确标注的项目改编配方，尚未经过厨房实测或营养师审核。新对话、数量规划表单和西餐结果为英文；支持中文输入。旧版兼容界面仍保留中文。新增五天备餐工作区使用文档筛选子集；厨房耗时、批量容量和冷冻后口感尚未经过实测。

## 课程版主线与大规模数据

重新核对课程要求后，后续按 [新版里程碑](../docs/course-roadmap-v2.md) 推进：大规模数据分析与检索实验、产品整合、精确数据质量、独立评估及交付。上面的50道菜是精确计算子库，不代表项目只使用50条数据。

完整母库已重新扫描：原始 **522,517** 条，保留 **518,817** 条检索记录，其中 **304,693** 条为规则筛选的午餐候选。新增完整缺失统计、分布与相关性分析、作者来源旁表及人工抽查样本。它们不自动获得精确营养、库存或备餐资格；命令行及网页 **Meal planner → Explore recipe ideas** 已接入食材匹配、BM25、本地向量和混合检索；普通推荐与精确计算资格分开。

```bash
# 全量清洗与探索分析；不需要模型凭证，不改正式菜谱或用户菜单
.venv-langgraph/bin/python scripts/prepare_corpus.py
# 可选 Matplotlib 图表；使用安装了 Matplotlib 的解释器
python3 scripts/plot_corpus_analysis.py data/processed/corpus-v2/<timestamp>
```

详细规则、实际数据问题、复现方法和后续边界见 [大库数据说明](../docs/corpus-foundation-v2.md)。生成数据保留在本地，不上传 GitHub。新 M3.1 已建立覆盖518,817条记录的关键词与食材匹配索引，详情及命令见 [大库检索说明](../docs/corpus-retrieval-v1.md)。语义与混合检索已实现，复现与四方法比较见 [本地向量检索说明](../docs/corpus-semantic-retrieval-v1.md)。网页已以 Meal planner 为统一入口，内部可切换 Plan my lunches 与 Explore recipe ideas；支持从规划聊天进入搜索、保留旧计划并将明确拥有的食材名称送入新数量规划；详见 [M4产品整合](../docs/product-integration-v1.md)。已补上连续修改时间/排除条件、读取指定结果的原始做法、失败保留旧结果及库存确认重置；统一入口与视图切换保留状态的改动完成后，405项回归检查通过。更广自然语言表达、人工体验验收、相关性标注和独立效果评估仍待完成。

新版 M4 已增加可复现的端到端验收：18项关键检查及7步正式菜谱库流程通过，另用3次真实模型请求验证了初次规划、追加食材和只换主食。运行 `.venv-langgraph/bin/python scripts/evaluate_product_acceptance.py` 默认不调用付费模型。完整说明见 [产品整合验收](../docs/product-integration-v1.md)。M2 的40条抽查已整理成四份每人10条的材料，操作见 [数据抽查材料](../docs/corpus-foundation-v2.md)；目前尚未由人工填写审核结果。

精确规划扩充已增加 [全库可计算性审计](../docs/milestone-5-data-coverage.md)：脚本扫描全部518,817条保留数据，直接标准化候选为0；48,210条结构较完整、需要回源补单位/身份信息，其中25,451条属于现有午餐候选。数字用量没有单位时不当作克数。两次完整运行结果一致，411项回归检查通过；现有50道菜及用户计划保持不变。运行：

```bash
.venv-langgraph/bin/python scripts/audit_calculability.py --corpus-run data/processed/corpus-v2/20261202T042149926430Z
```

Allrecipes 备选源已完成固定版本下载与1,000条唯一来源样本审计：32,722行、32,719道不同菜谱；样本996条能识别至少一个单位，但981条含体积单位、407条含适量/可选表达，当前精确克数与食材身份门槛下仍为0条直接通过。报告与抽样可重复生成，现有规划库不变。命令：`.venv-langgraph/bin/python scripts/audit_allrecipes.py`。详见 [Allrecipes审计](../docs/milestone-5-data-coverage.md)。

## LangGraph 流程与回退

已增加可切换的 LangGraph 编排，继续复用现有规划规则和计算函数；M2 后模型接口改为自己运行的 Ollama。默认 `auto`：当前 Python 环境安装了 LangGraph 就使用图流程，否则使用原实现。当前独立环境 `.venv-langgraph` 已安装图运行时，原 `.venv` 保留供回退。

```bash
# 使用新的独立环境启动 LangGraph 网页
python scripts/start_web.py --workflow langgraph
# 停止上述服务器后，切回原环境和流程
python scripts/start_web.py --workflow legacy
```

新克隆的项目需先创建 `.venv-langgraph`，运行该环境的 `python -m pip install -r requirements-langgraph-lock.txt`，再完成数据与 Google 配置。`python scripts/check_workflow.py` 可查看当前解释器选择的流程；要检查图环境，用 `.venv-langgraph/bin/python scripts/check_workflow.py`。

回退基线是 GitHub 提交 `850c806`，会话仍使用原 JSON 格式，切换流程不要求清空库存或重建菜谱。此次接入未启用 LangGraph 的中途检查点重放或新的自动模型循环。安装、流程图、验证和完整回退说明见 [LangGraph 接入说明](../docs/langgraph-integration.md)。

## 启动英文西餐演示

从 GitHub 克隆后需要自行重建本地数据。先准备 [数据说明](../data/README.md) 中的 Foundation Foods 2026-10 ZIP，保存为 `data/raw/diet-data-check/usda_sample.zip`，然后运行：

```bash
source .venv/bin/activate
python -m pip install -r requirements-data.txt -r requirements-ui.txt
# 已有 SR Legacy ZIP 时跳过下载命令
python scripts/download_sr_legacy.py
python scripts/fetch_western_recipe_sources.py
python scripts/build_western_recipe_dataset.py
python scripts/check_western_data.py
python scripts/expand_recipe_catalog.py --fetch-sources --activate
# M5 adds two source-backed mains and recipe-specific preparation reviews
python scripts/build_m5_release.py --fetch-sources --activate
python -m streamlit run app.py
```

已有输出时不要重复覆盖；更换配方后可用 `build_western_recipe_dataset.py --overwrite` 重新构建，再运行激活脚本。详细来源、许可证和重建步骤见 [英文西餐说明](../docs/western-recipe-dataset.md)。该演示不需要 Food.com 大文件或检索索引；表单生成、换菜与采购计算不调用模型，也不需要 Google 凭证。自然语言对话使用 [本地模型服务](../docs/self-hosted-model-m2.md)，无需 Google 凭证；先启动模型服务再启动网页。

打开 `http://127.0.0.1:8501`，默认进入英文对话，可点击 **Try a three-lunch example** 免费测试。也可切换到 **Portions and nutrition**，点击 **Fill example**，选择蛋白质类别和配菜，然后点击 **Generate plan**。**Swap main dish and recalculate** 只替换指定天的主菜，并重新计算采购数量；保存的网址可恢复计划。每餐可展开方法、原食谱链接、项目改编说明和营养来源。源码仓库为私有时，项目配方链接需要仓库访问权限。

原始下载、生成的菜谱库、测试产物、个人会话和凭证不上传 GitHub。仓库中的 `config/western_recipes_en_v1/` 是重建所需的项目配方、食材映射与来源清单，不是用户生成的菜单。

旧版 10 道库仍可运行 `python scripts/build_quantified_catalog.py` 构建。旧计划按原始校验值恢复；新数量请求优先使用西餐库。按食材种类的 Food.com 检索流程仍见下方说明。

## Milestone 1：数据基础检查

已加入统一质量检查、56 种食材的独立名称词典、14 类需要追问的输入，以及三个基础主食组件。运行 `python scripts/check_western_data.py --overwrite` 可刷新本地报告。数据不完整、来源不对应或计算不一致时，激活脚本会拒绝替换当前库；正常更新会归档旧库，以恢复已有计划。

当前 34 道主菜中，24 道缺主食组件、9 道未达到项目的蔬菜组件阈值。搭配缺口已标注，M3 已接入主食与蔬菜自动补齐。词典已用于新西餐对话的食材分类与追问，旧版兼容对话仍使用原有处理方式。详见 [Milestone 1 数据说明](../docs/milestone-1-data-foundation.md)。

## Milestone 2：英文多轮对话（已完成验收）

新对话与表单共用 40 道西餐。追加库存会保留原条件，先确认具体食材、重量口径及是否必须安排；明确要求使用的食材会接受整份菜单的约束检查。未用食材会显示候选覆盖与原因，不会因为共享前 50 条检索结果而默默消失。支持修改库存、天数、每餐营养目标、蛋白质类别、配菜及指定某天的主菜。

换菜条件现在会跨轮保留：先说“换成鱼”、再说“第二天”，不会丢失鱼类要求；同一句追加库存并换菜会在补齐信息后自动续办。聊天及按钮都可取消待确认修改，原菜单和已确认条件保留。冲突提示会指出具体目标或食材。

运行 `.venv-langgraph/bin/python scripts/evaluate_m2_acceptance.py` 可验收 M2 六项要求；检查不得跳过必需案例。 六项共 30 个定向检查已通过，11 月 25 日的完整回归测试 228 项通过；新增英文 12 步、中文 5 步真实模型验收已分次完成。结果及复测过程见 [M2 验收记录](../docs/milestone-2-acceptance.md)。M3 已进一步接入自动主食搭配，M4 已接入独立五天备餐工作区；独立对照实验仍属于 M5。

聊天中输入模糊食材（例如 `I have some chicken`）后，可在 **Confirm your ingredients** 表单里选择具体食材、填写 g/kg 重量并确认称重状态；已知数量和天数会自动填入。点击 **Confirm and plan** 会保留其他条件并继续规划，不会额外调用模型。下拉框只显示当前食材相关的类型（例如牛肉仅显示牛肉、蔬菜仅显示蔬菜）；已确认的具体食材会携带完整食品说明提交，避免被当成模糊类别反复追问。不确定或未收录的食材不会自动替换；可保留待确认状态继续聊天，或明确选择 **Remove from inventory**。

英文午餐初次规划会在已确认的限制和正常份量范围内，优先覆盖、利用现有食材，再比较新增食材和采购缺口；库存是选菜偏好，不会自动变成“只能吃这种肉”的限制。利用量按已有数量封顶，不会为了清空库存任意放大份量。生成后可按天替换主菜、主食或配菜；指定其他肉类仍然可选，原有排除条件和营养目标继续保留。组合搜索有数量上限，不保证全局最优。

旧对话可点击 **Continue in Western planner** 迁移食材名称和条件，原会话保留。详见 [M2 英文对话说明](../docs/milestone-2-western-chat.md)。

## Milestone 3：完整午餐组合

已接入主菜、主食与蔬菜自动搭配。主菜已有的组件不会重复添加；缺少时从 3 个基础主食组件及 6 道蔬菜配菜中选择。整餐检查营养目标、排除食材和指定食材，合并库存与采购需求。网页和英文对话支持单独替换某天添加的主食或配菜，保留主菜及其他日期；原配方内已有的组件需要通过换主菜来调整。

34 道主菜在标准份量、无排除或目标限制时共有 187 种符合项目组件规则的组合。组合数不是新增菜谱数，也不代表专业营养均衡认证。规划采用宽度 96 的有界搜索，不声称全局最优；搜索受限时会明确提示，保留原计划。

```bash
.venv-langgraph/bin/python scripts/evaluate_m3_acceptance.py
```

M3 六组要求共 29 项定向检查全部通过，完整回归测试 257 项通过；验收同时检查真实目录中的组合覆盖与整餐算术。可选的 `scripts/evaluate_m3_live.py` 使用最多 5 次真实模型调用并可能计费。新对话启用 M3，旧计划继续绑定原目录和模式。实现、边界和实际验收记录见 [M3 说明](../docs/milestone-3-complete-lunches.md)。

## Milestone 4：五个工作日备餐

已新增英文 **Five-day meal prep** 工作区，支持一人、周一至周五午餐、一次准备或增加一次周中准备，以及每天不同／适度重复／减少准备组的偏好。M3 原有 1–3 天规划接口和旧会话保持独立。

原有 40 道菜保留；母库扩充后共 48 道菜和 7 个主食组件有明确文档审查记录。M5 更新后，目前备餐启用 **22 道主菜、10 道熟蔬菜配菜、7 个主食组件**。这是项目文档筛选，不是厨房、冷冻口感或食品微生物验证。没有为了增加数量而自动编造菜谱或新增未经核验的营养数据。

系统按实际准备窗口和食用日期生成冷藏／冷冻安排，按每份方法整理准备组，合并五天库存与按准备次序分开的采购量。冷藏计划使用项目保守的 72 小时上限，从准备窗口开始计时；不能把周日做的五份饭全部默认冷藏到周五。换某天菜单后，准备组、食材需求和采购量同步重算。每份及时分装冷却，不等整场烹饪结束。具体条件和来源见 [M4 说明与验收](../docs/milestone-4-meal-prep.md)。

```bash
.venv-langgraph/bin/python scripts/build_prep_library.py
.venv-langgraph/bin/python scripts/evaluate_m4_acceptance.py
python scripts/start_web.py --workflow langgraph
# 打开后选择 Five-day meal prep
```

M4 六组要求共 **44 项检查通过**，完整回归 **301 项通过**，另有五条连续真实模型操作验收通过。数据审查表可在新工作区查看或下载，也可打开本地生成的 `data/processed/meal-prep-review-v1/review.md`。精确到分钟的厨房排程、多人份数和实际冷冻口感测试仍未完成；M5 为独立正式评估。

## 母库数据扩充：主食和熟蔬菜

从已下载的 522,517 条 Food.com 原始记录中筛选实用组件，并逐条恢复核对 12 个公开原始来源，新增 8 道熟蔬菜配菜和白米、糙米、藜麦、库斯库斯 4 个基础主食组件。克数、单人份和做法明确标为项目改编；没有把原始库缺失的单位、数量范围或“适量”猜成克数。新增四种谷物的营养映射来自已有 USDA 原始存档，不使用食谱网页的未知份量营养值。

米饭额外携带一小时内及时分装冷却的项目指引及来源，强调复热不能补救不当储存。新库已有普通对话、五天备餐、库存与采购集成检查；完整回归 **314 项通过**。旧数据版本和计划保留，开启新会话后使用扩充数据。清单、来源、改编和重建步骤见 [母库扩充说明](../docs/catalog-expansion-v2.md)。

## M5：数据覆盖与首批补齐

新版保留原有48道菜，新增 **Garlic and Parsley Lamb Patties** 和 **Olive Oil and Black Pepper Baked Cod**，共50道菜、7个独立主食组件和60种食品档案。五道现有配方新增了绑定具体做法的备餐文档审核；备餐主菜由15道增至22道。鸡胸肉、牛上腰脊、鳕鱼和羊肉末从没有备餐主菜变为各有一道，羊肉和虾的备餐选择也增加了。裹粉鳕鱼仍待审。

新增克数和做法明确标注为项目改编，不是将原网页单位自动换算为克数。原网页的未知脂肪比例、烹饪耗时、熟重和冷冻口感均不猜测。两道新菜复用已有 USDA 食品档案；没有新增未经核验的营养数据。

```bash
# 原始英文数据及 v2 组件来源准备好后，构建、检查并激活 M5
.venv-langgraph/bin/python scripts/build_m5_release.py --fetch-sources --activate
# 查看当前覆盖情况，不改正式数据
.venv-langgraph/bin/python scripts/audit_m5_coverage.py
```

M5 必须成对重建菜谱和备餐库；旧版单独激活脚本会阻止将现有 M5 数据降级。来源发生变化、缺失或审核绑定不符时会停止，不会自动替换候选。旧库归档，旧计划按原始数据恢复；新对话使用新版数据。

本轮365项完整回归、M3的29项与M4的44项验收通过；另有两道新菜及五种目标食材的7组真实数据检查通过。以上为功能和数值检查，没有新增真实模型调用，也不代表厨房验证。M5 剩余团队试做及更广食材覆盖见 [M5数据进度](../docs/milestone-5-data-coverage.md) 和 [试做记录指南](../docs/m5-kitchen-trials.md)。

## 验收与菜单质量

规划和换菜已增加 `quality-1` 规则：至少匹配一种非基础调料食材，过滤明确配菜/腌料标题，综合考虑已用食材、菜型重复与补购负担，并提示部分步骤疑似漏列食材。明确单步耗时超过用户上限的候选会排除。规则不保证完整午餐，也不会自动猜补来源食材或购买数量；部分输入的补购种类仍可能增加。新规则只作用于新生成或新换入的菜。

```bash
python scripts/evaluate_acceptance.py
```

20 个人工编写意图的自动流程案例使用真实食谱库，不调用模型；它们不代表自然语言识别准确率。报告输出到被 Git 忽略的 `data/processed/evaluation/`。四人分工、人工评估和当前限制见 [验收说明](../docs/acceptance.md)。

## 项目目标

面向工作日忙碌、具备基础烹饪能力的学生与上班族，帮助用户减少想菜单、整理采购和准备带饭的时间。

重点研究：用户连续修改需求后，系统能否保留已确认的限制，并保持菜单、食材需求、营养估算和采购清单一致。

## 计划支持的场景

| 场景 | 示例 |
| --- | --- |
| 现有食材规划 | “我有鸡肉、鸡蛋和番茄，安排三天午餐。” |
| 营养目标规划 | “按照我确认的能量和蛋白质目标，安排下周午餐。” |
| 食材与营养结合 | “优先用掉这些食材，同时尽量满足营养目标。” |
| 周末集中备餐 | “周日集中准备五个工作日的带饭，给出做法与分装安排。” |

用户可以取消餐次、替换菜品或更新库存。助手应重新检查受影响的计划；信息不足时追问，条件冲突时说明并让用户选择调整。

### 第一阶段范围

先完成**单人、三天午餐、按食材种类匹配、允许补购**的流程：

1. 输入食材与偏好，补全必要信息。
2. 检索真实食谱，生成每日菜单、做法和缺少的食材种类。
3. 替换一餐，并保留之前确认的要求。

随后再加入核验食谱上的精确用量计算、营养目标、五天计划和集中备餐。精确库存扣减不是第一阶段已具备的能力。

## 技术方案（拟议）

```text
用户输入 → LLM 理解与追问 → 结构化需求与对话状态
                                  ↓
                           食谱检索与候选筛选
                                  ↓
                      规划工具、数值计算与约束检查
                                  ↓
                       菜单、做法、采购与备餐说明
                                  ↑
                           用户修改后重新检查
```

- **LLM**：通过自己运行的 Qwen3-8B/Ollama 提取结构化修改；本地对话状态负责澄清、保留条件并调用规划或换菜工具。
- **检索**：已实现 SQLite 食材倒排检索与显式别名匹配，后续比较向量或混合检索；可选使用 Sentence Transformers 和 FAISS。
- **Python 工具**：处理份量、营养估算、食材需求与约束，避免由模型直接编造数值。
- **Streamlit**：提供本地网页、英文数量规划表单、每日菜单、换菜和购物清单导出。

## 数据来源

| 来源 | 用途 |
| --- | --- |
| [Food.com Recipes and Reviews](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews) | 食谱检索、食材列表和制作步骤；已下载并进行结构扫描的文件包含 522,517 条食谱。 |
| [USDA FoodData Central](https://fdc.nal.usda.gov/download-datasets/) | 补充食品营养数据；本地初始样本为 Foundation Foods 2026-10，包含 424 条食品记录，并非完整 USDA 数据库。 |
| [USDA 食品储存指导](https://ask.fsis.usda.gov/article/How-do-I-handle-leftovers-safely/) | 为后续集中备餐的储存安排提供参考。 |

### 数据质量边界

原始食谱存在单位缺失、份数不完整及食材与用量列表不对应的问题。字段存在不代表数值准确。

项目计划维护**大规模检索库**与**经过核验的可计算食谱子库**。份量缩放、库存扣减及营养计算只用于数据足够完整的记录；缺失单位和份数不会由 LLM 猜补。大库规模不等于可精确规划子库规模。

原始数据、索引、个人配置及虚拟环境不上传 GitHub。团队成员需自行下载数据并遵守来源的使用条款。

## 环境配置

建议使用 Python 3.12。基础配置不需要 Docker、Node.js 或 GPU。

### 1. 获取项目并创建独立环境

私有仓库需要使用有访问权限的 GitHub 账号：

```bash
git clone https://github.com/WestYu531/mealplan.git
cd mealplan
python3.12 -m venv .venv-langgraph
source .venv-langgraph/bin/activate
```

Windows PowerShell 使用 `py -3.12 -m venv .venv` 创建环境，再运行 `.venv\Scripts\Activate.ps1` 激活。

### 2. 安装依赖

```bash
python -m pip install -r requirements-langgraph-lock.txt
```

需要向量检索时再安装可选依赖：

```bash
python -m pip install -r requirements-retrieval.txt
```

当前 macOS/Python 3.12 图运行环境使用 `requirements-langgraph-lock.txt` 的已验证版本；其他平台需另行验证。模型运行时和权重另按固定摘要安装，见 M1/M2 说明。

### 3. 配置本地文件

首次配置时，将 `.env.example` 复制为 `.env`；已有 `.env` 时保留其中设置，不要覆盖。

| 配置项 | 用途 |
| --- | --- |
| `LLM_PROVIDER` | 必须为 `ollama`；其他值明确报错，不回退到云端 |
| `LLM_MODEL` | 固定本地别名 `mealplan-qwen3-8b-m1` |
| `MEALPLAN_LOCAL_BASE_URL` | 可选本地回环地址；默认 `http://127.0.0.1:11435` |
| `RECIPE_DATA_PATH` | 食谱 Parquet 文件位置 |
| `USDA_DATA_PATH` | USDA 数据压缩包位置 |
| `USDA_API_KEY` | 仅后续在线访问 USDA API 时需要；本地文件读取无需配置 |

当前模型推理无需 API Key、ADC 或 Google 登录。请按 [M2 启动说明](../docs/self-hosted-model-m2.md) 运行本地服务。历史 Google 配置仅用于过去的离线实验记录，不是运行时备用接口；不要上传 `.env` 或登录凭证。

### 4. 下载数据并检查环境

#### 为什么仓库里没有原始数据？

食谱文件 `recipes.parquet` 为 178,723,234 字节（约 170.4 MiB），超过 GitHub 普通 Git 仓库的单文件 100 MiB 限制。可以使用 Git LFS 或外部存储分发，但本项目目前采用从来源下载的方式。[GitHub 文件大小说明](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)

USDA 初始数据包仅约 697 KB，并非因为太大而无法上传；目前为了统一数据获取方式，同样未纳入仓库。克隆仓库不会自动获得这些数据。

#### A. 下载 Food.com 食谱

1. 打开 [Food.com Recipes and Reviews（Kaggle）](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews)；若页面要求登录，先登录或注册 Kaggle。
2. 在数据文件列表中选择 **`recipes.parquet`** 并下载。初期不需要 `recipes.csv`、`reviews.csv` 或 `reviews.parquet`；不要选择名称相似的其他 Food.com 数据集。
3. 如果下载结果是 ZIP，先解压，找到里面的 `recipes.parquet`；不要仅将 ZIP 改名成 Parquet。
4. 在项目中创建 `data/raw/diet-data-check/`，将食谱文件放入其中。

本次检查使用的 `recipes.parquet` 为 178,723,234 字节，包含 522,517 条记录。数据发布方更新版本时，文件大小与条数可能变化，需要重新核验。

#### B. 下载 USDA 营养数据

1. 打开 [USDA FoodData Central 下载页](https://fdc.nal.usda.gov/download-datasets/)。
2. 选择 **Foundation Foods → October 2026 → JSON**。不需要下载完整全库或 Branded 数据；页面更新后可在历史版本中查找。
3. 也可以使用该版本的[官方 ZIP 下载链接](https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_foundation_food_json_2026-10-29.zip)。
4. 将下载的 ZIP 重命名为 `usda_sample.zip`，放入 `data/raw/diet-data-check/`。**这里保留 ZIP，不需要解压。**

该文件原名为 `FoodData_Central_foundation_food_json_2026-10-29.zip`。本次检查的文件为 696,866 字节，解析出 424 条食品记录；这是 Foundation Foods 的这个版本，不是完整 USDA 数据库。下载和读取本地文件不需要 USDA API Key。

#### C. 确认目录与配置

准备完成后，目录应为：

```text
mealplan/
└── data/
    └── raw/
        └── diet-data-check/
            ├── recipes.parquet
            └── usda_sample.zip
```

`.env` 中的数据配置应为：

```dotenv
RECIPE_DATA_PATH=data/raw/diet-data-check/recipes.parquet
USDA_DATA_PATH=data/raw/diet-data-check/usda_sample.zip
```

如果使用其他位置或文件名，请修改上述配置，不要提交本机 `.env`。已有数据的成员无需重复下载；之前的审计结果、网页元数据和原始下载包不是运行环境检查的必要文件。

激活独立环境后，在项目根目录运行：

```bash
python scripts/check_environment.py
```

输出中 `data.RECIPE_DATA_PATH.exists` 和 `data.USDA_DATA_PATH.exists` 都应为 `true`。若为 `false`，检查文件位置、文件名及 `.env` 配置。

脚本只检查路径是否存在、依赖版本和配置是否填写，不验证文件内容或菜单功能，也不会自动下载或安装内容。更换数据版本后，仍需重新做数据质量检查。

## 仓库结构

```text
mealplan/
├── README.md
├── .env.example
├── .gitignore
├── requirements.txt
├── requirements-retrieval.txt
├── scripts/
│   └── check_environment.py
├── app.py                # 本地 Streamlit 网页
├── src/meal_agent/       # 清洗、检索、规划、换菜、对话及共用保存接口
├── data/
│   ├── README.md
│   ├── raw/             # 本地原始数据
│   ├── processed/       # 本地清洗数据
│   └── verified/        # 后续核验的规划食谱
├── indexes/             # 本地检索索引
└── docs/                # 后续接口与开发文档
```

`.gitkeep` 仅用于保留空目录，不代表对应模块已实现。

## 开发计划与分工建议

| 阶段 | 交付目标 |
| --- | --- |
| 1 | 统一数据格式，完成食谱检索、三天午餐和一次修改流程 |
| 2 | 核验食谱单位与份数，加入用量、库存和采购计算 |
| 3 | 加入营养目标与五天规划，处理连续修改和条件冲突 |
| 4 | 增加集中备餐，完成实验、部署与报告 |

四人建议分别负责数据与营养核验、检索、对话与规划工具、网页集成与评估。分工尚未绑定具体成员，接口与集成由团队共同确认。

## 评估计划

比较直接 LLM、RAG 规划器，以及加入结构化状态、计算与约束检查的完整 Agent。主要检查约束违反率、营养目标偏差、采购清单一致性及多轮修改后的要求保留情况。

开发案例与正式测试场景分开；目前尚未实施对比实验，也没有性能结果。



## 本地模型连接检查

先运行 `.venv-langgraph/bin/python scripts/serve_local_model.py`，再运行 `.venv-langgraph/bin/python scripts/check_local_model.py` 验证固定模型；加 `--generate` 可测试真实本地生成。`check_google_model.py` 和 Google 配置文档保留为历史实验资料，当前网页不使用该接口。

## 数据清洗（已实现）

安装最小数据依赖，并从原始食谱生成统一格式：

```bash
python -m pip install -r requirements-data.txt
python scripts/prepare_recipes.py
```

生成 `data/processed/foodcom/recipes_clean.parquet`、`recipes_lunch.parquet`、质量报告及人工检查样本。已有结果时默认拒绝覆盖；确认重新生成时使用 `--overwrite`。

午餐文件只是类别和标签规则筛选的候选库，不代表经过人工核验的完整午餐。当前记录均标记为不可直接精确计算，原始数量与食材列表分别保留，没有猜补单位和营养口径。

字段和运行约定见 [数据接口说明](../docs/data-schema.md)。边界测试：

```bash
python -m unittest discover -s tests -v
```

数据清洗、本地检索和规则菜单规划不调用模型，不消耗模型额度。

## 本地食谱检索（新增）

已支持根据食材名称列表检索午餐候选，显示缺少食材、制作步骤和来源时间。第一次使用先建立索引，之后直接搜索：

```bash
cd ~/Desktop/meal-planning-agent
source .venv/bin/activate
python scripts/build_recipe_index.py
python scripts/search_recipes.py --ingredients "鸡胸肉, 西兰花, 鸡蛋" --top-k 3 --max-minutes 30
```

此命令用于按食材种类检索，不包含精确库存扣减或营养计算。无需模型调用。使用方式与匹配边界见 [docs/recipe-search.md](../docs/recipe-search.md)。

## 多日午餐与合并购物清单（新增）

已有索引后，直接运行：

```bash
python scripts/plan_meals.py --ingredients "鸡胸肉, 西兰花, 鸡蛋" --days 3 --max-minutes 30
```

生成逐日菜单草案、原文做法和按食材种类去重的购物清单，自动保存至 `data/processed/plans/时间戳/meal-plan.md` 和 `meal-plan.json`。重复运行会保留旧计划。支持 1–7 天，默认 3 天、对象 1 人；来源份数尚未缩放，尚不计算克数、热量或库存消耗。候选不足时明确列出未安排的日期。详见 [docs/meal-planning.md](../docs/meal-planning.md)。

## 替换某一天（新增）

将 `--plan` 改成自己已生成的计划 JSON 路径：

```bash
python scripts/replace_meal.py --plan data/processed/plans/demo-three-lunches/meal-plan.json --day 2
```

保留其他餐次和原条件，重新计算整份购物清单，成功后另存新版。没有符合条件的替代菜时保留原计划；连续换菜时使用新版 JSON，可避免重新选回已换掉的菜。无需模型调用。测试生成的计划不纳入 GitHub。

## 自然语言对话（新增）

完成数据索引和个人 Google 配置后：

```bash
source .venv/bin/activate
python -m pip install -r requirements-chat.txt
python scripts/chat.py --session my-test
```

输入“我有鸡胸肉、西兰花和鸡蛋，安排三天午餐，每天30分钟以内”，然后说“第二天换一道菜”。信息不足会先追问。`/show` 查看已有菜单，`/quit` 退出；再次使用同名会话会恢复进度。普通文字调用 Google 模型，可能计费，菜单仍来自本地真实食谱。会话和生成文件不纳入 GitHub。完整说明和当前边界见 [docs/conversation.md](../docs/conversation.md)。

也支持“我想吃鸡肉、牛肉和一些蔬菜”：想吃的偏好与已有库存分开处理，笼统类别会自然追问，后续补天数不会丢掉前文。用户明确授权后才替其挑选具体蔬菜；库存未确认时清单列出全部所需种类供核对。格式不完整的模型回复只提示重试并保留旧状态，不显示原始解析报错。


## Reproduce the expanded planning-data candidates

See [the raw-to-candidate reproduction guide](../docs/data-reproduction.md) for pinned
source downloads, Python dependencies, a single pipeline command, checksums and
coverage limits. Start with `python scripts/reproduce_planning_data.py preflight`;
run `python scripts/reproduce_planning_data.py run` once inputs are verified.
The historical 83,942 candidates and 865 fully major-input-mapped batches are
different evidence tiers, not interchangeable qualified-recipe counts.
