# 本地食材检索

在项目根目录运行。无需 Google 登录、联网或模型调用，不产生模型费用。

```bash
source .venv/bin/activate
python scripts/build_recipe_index.py
python scripts/search_recipes.py --ingredients "鸡胸肉, 西兰花, 鸡蛋" --top-k 3 --max-minutes 30
```

索引只需建一次，默认使用完整午餐候选库 `data/processed/foodcom/recipes_lunch.parquet`，生成 `indexes/recipes.sqlite`。已生成时不会默认覆盖。更改清洗数据或别名表后，用 `python scripts/build_recipe_index.py --overwrite` 重建。搜索会检查来源路径、大小、修改时间和别名哈希，避免继续使用旧索引。运行时使用项目 `.venv`，不要用缺少依赖的 Conda base。

返回菜名、匹配食材、缺少食材、本菜没用到的已有食材、来源总时长/份数、制作步骤和来源链接。菜名和做法保持英文原文；链接按来源编号构造，未逐条核验。结果来自真实数据，不使用模型编造食谱。

## 匹配与排序

输入为逗号、中文逗号、顿号、分号或换行分隔的**食材名称列表**，不是整段自然语言。支持英文名和 `config/retrieval_aliases.json` 中明确列出的少量中文名。未知名称会显示提示，不自动猜测。米饭对应 cooked rice，大米对应 rice。

按以下顺序排序：匹配到的已有食材种类数降序；缺少种类数升序；来源总时长短者优先（未知排后）；ID 保证稳定顺序。至少匹配一种才返回。重复查询名称和同义名只计一次。最多返回 50 条。设置 `--max-minutes` 时，未知总时长的记录被排除，来源总时长可能包含腌制等等待时间。

SQLite 倒排表只匹配规范化的完整食材名，不做子串猜测。鸡汤不等于鸡胸肉，熟米饭不等于生米，egg substitute 不等于 egg。别名表将去骨/去皮鸡胸归到鸡胸**种类**，这只说明种类相符，不表示带骨或带皮库存可直接按原步骤使用。冷冻、新鲜、生熟等未显式配置的修饰词保持区分，因此可能漏检。当前不使用向量相似度。

缺少清单包含调料；不默认用户一定有盐或油。不判断克数是否足够，不自动配对来源用量列表，不做营养或过敏认证。搜索命令保留原有排序，可能返回配菜；多日规划和换菜在检索之后另做质量筛选与排序，见 [规划说明](meal-planning.md)。

## 给后续模块使用

```bash
python scripts/search_recipes.py --ingredients "chicken breast, broccoli, egg" --top-k 3 --max-minutes 30 --json
```

JSON 顶层含 query_ingredients、unrecognized_ingredients、max_minutes、matching_scope 和 results。每条结果包含稳定 recipe_id、原文 ingredient_names/instructions、来源字段和质量标记，以及 matched_ingredients、missing_ingredients、unused_query_ingredients、matched_type_count、missing_type_count。所有未知来源时长/份数保持 null。

Python 接口位于 `src/meal_agent/retrieval.py`。`search()` 接受已打开的只读索引连接、食材列表、别名配置、limit 和可选 max_minutes，便于后续规划模块调用。

## 验证

```bash
python -m unittest discover -s tests -v
```

检索测试使用可控小库验证排序、调料缺失、别名去重、中文映射、错误匹配边界、未知时长过滤、过期索引检测和失败重建保护。真实库检索的相关性仍需要组员人工评估。
