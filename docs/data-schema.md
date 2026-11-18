# 食谱清洗与数据接口（v1.0）

## 运行

从项目根目录，使用独立环境的 Python：

```bash
python -m pip install -r requirements-data.txt
python scripts/prepare_recipes.py
```

默认输入读取 `.env` 或进程环境中的 `RECIPE_DATA_PATH`；未配置时使用 `data/raw/diet-data-check/recipes.parquet`。相对路径均相对于项目根目录。无需 Google 登录、API Key 或模型请求。

先做小批试跑可运行：

```bash
python scripts/prepare_recipes.py --limit 1000 --output-dir data/processed/smoke
```

已有输出时默认拒绝覆盖。确认需要重新生成后添加 `--overwrite`；只替换本脚本的五个输出文件，不改动原始文件。中途失败时临时输出会清理，原有完整文件会保留。

## 输出

默认输出位于 `data/processed/foodcom/`，已被 `.gitignore` 排除：

| 文件 | 内容 |
| --- | --- |
| `recipes_clean.parquet` | 去掉无效记录、非食品类别及指定重复记录后的检索大库 |
| `recipes_lunch.parquet` | 根据类别和标签筛掉明显非午餐内容的候选子集 |
| `quality_report.json` | 输入哈希、规则哈希、原始条数、保留与拒绝数量、质量标记 |
| `quality_report.md` | 面向阅读的质量报告 |
| `recipe_samples.json` | 固定随机种子抽取的最多 20 条午餐候选，供人工检查 |

午餐候选不代表营养完整、实际好吃、适合储存或适合所有人。没有任何记录因本轮清洗就成为“经过人工核验的规划食谱”；`data/verified/` 暂未填充。

## 统一字段

| 字段 | 类型 | 含义与使用约定 |
| --- | --- | --- |
| `recipe_id` | string | 稳定标识，如 `foodcom:39`；模块间传递此 ID，不靠菜名关联 |
| `source_recipe_id` | int64 | 原网站菜谱编号 |
| `source` | string | 来源声明 |
| `source_url` | string | 根据标题与编号构造的原站链接，不是逐条访问验证后的地址 |
| `source_url_status` | string | 当前为 `constructed_from_id_not_checked` |
| `title`, `description` | string | 标题和介绍；清理实体编码与空白，保持原语言 |
| `category` | string | 原始类别，缺失为空字符串 |
| `tags` | list[string] | 原始标签，用于检索和规则筛选 |
| `ingredient_names` | list[string] | 保留来源语义的食材名；不保证原始网站列举完整 |
| `ingredient_names_normalized` | list[string] | 大小写、空白和小型显式别名表标准化后的食材名 |
| `ingredient_quantities_raw` | list[string or null] | 来源用量列表，独立保留；**不能直接与食材列表 zip 配对** |
| `instructions` | list[string] | 原文制作步骤；本轮没有翻译或用模型改写 |
| `servings` | nullable int32 | 来源中的有效正整数份数；未知为 null |
| `yield_text` | string | 来源的文本产量描述；未转换为份数 |
| `prep_minutes`, `cook_minutes`, `total_minutes` | nullable float64 | 解析来源 ISO 时长；未知为 null，可能包括等待与腌制，不等于动手时间 |
| `calories_kcal_source` | nullable float64 | 来源热量数值；非有限值或负值变为 null |
| `protein_g_source`, `fat_g_source`, `carbohydrate_g_source` | nullable float64 | 来源营养数值；非有限值或负值变为 null |
| `nutrition_basis` | string | 当前统一标记来源口径未核验，不能自动视为每份或再除以份数 |
| `lunch_candidate` | bool | 类别与标签规则筛选结果 |
| `lunch_exclusion_labels` | list[string] | 导致不进入午餐候选的标签 |
| `precise_calculation_ready` | bool | 本轮统一为 false：单位、配对与营养口径尚未核验 |
| `quality_flags` | list[string] | 可重叠的质量标记，供后续过滤和人工核验 |
| `search_text` | string | 标题、类别、标签、食材名及介绍组成的检索文本 |
| `content_fingerprint` | string | 内容去重指纹，包含食材、用量、步骤、份数和营养原值 |

## 清洗规则与边界

- 缺少有效 ID、标题、食材或步骤的记录不进入检索库；保留拒绝数量。
- 非食品类别由 `config/data_policy.json` 显式列举，不通过 LLM 推断。
- 标题不同但食材、用量、步骤、份数和营养原值相同的记录按内容指纹去重，保留输入顺序中的第一条。此处没有实现近重复检测。
- 午餐筛选精确匹配规范化后的类别或标签。甜点、饮料、早餐、单独酱料等仍可保留在大库，但不进入当前午餐候选。咸派不会因为类别中含有 pie 就被误删。
- 别名规则在 `config/ingredient_aliases.json` 中维护，不去掉生熟、冷冻与新鲜等区别，不将鸡汤等同于鸡肉。
- 不修复未知单位，不假定所有数字都是克，不凭列表位置强行配对，不把缺失值当成 0。
- 本轮没有做 USDA 实体匹配、营养校正、过敏原认证或食谱来源逐条验证。

## 后续模块如何使用

- 检索模块优先读取 `recipes_lunch.parquet`，使用 `recipe_id` 回查完整记录。
- 在需求过滤中检查 `quality_flags`，时长未知不能直接算作满足“30 分钟以内”。
- 原始食材列表未人工核验，不应声称已全面验证忌口或过敏安全；制作步骤也可能提到配料表未列出的食物。
- 规划模块现阶段只做食材种类匹配和菜单组织；精确用量与营养计算等待可计算子库。
- 修改规则后重新运行生成数据，记录新的规则与输入哈希。不要手工直接修改生成的 Parquet。

## 检查

```bash
python -m unittest discover -s tests -v
```

测试覆盖未知单位、错位列表、缺失营养、重复判定、别名边界及午餐筛选等关键错误路径。它们不证明任何食谱已适合实际饮食规划。
