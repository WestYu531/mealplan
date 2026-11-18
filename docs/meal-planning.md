# 多日午餐候选计划与购物清单

## 自己测试

```bash
cd ~/Desktop/meal-planning-agent
source .venv/bin/activate
python scripts/plan_meals.py --ingredients "鸡胸肉, 西兰花, 鸡蛋" --days 3 --max-minutes 30
```

不需要重新清洗数据或建立索引。如果尚无索引，先运行 `python scripts/build_recipe_index.py`。无需新增依赖、联网或调用模型。

命令显示每天的菜谱、匹配食材、缺少食材、来源份数/时间、原文步骤以及合并购物清单。自动保存到 `data/processed/plans/时间戳/`：

- `meal-plan.md`：可以阅读和发给组员检查的菜单草案。
- `meal-plan.json`：后续网页、对话和修改功能可调用的结构化数据。

每次运行创建新目录，保留旧计划。也可以用 `--save-dir data/processed/plans/my-first-plan` 指定一个**尚不存在**的目录。`--json` 将终端标准输出切换为 JSON，保存路径仍输出到标准错误。数据和生成计划已被项目 `.gitignore` 排除。

## 选择逻辑

第一版面向单人午餐，默认 3 天，参数支持 1–7 天。调用已有检索模块获取最多 50 条匹配食谱，只在该候选池内选择。

每次优先覆盖之前没用到的已有食材，再优先使用更多已有食材、增加更少的新购物种类、缺少种类更少、来源时间更短的食谱。最后以 ID 打破平局，结果可重复。这是贪心启发式，不保证全库最优、菜系多样性或营养均衡。

重复 ID、相同规范化标题以及完全相同的规范化食材组合不会被重复安排；这不代表已识别所有相似菜。食材组合相同但做法不同的菜也可能被排除。若候选不足，不自动重复、不放宽时间、不编造菜谱：保留已选菜、列出未填日期，`status=insufficient_candidates`，命令退出码为 3。成功填满时仍标为 `status=draft`，退出码为 0；输入或文件错误退出码为 2。候选不足不代表全库不存在满足条件的食谱。

## 购物清单

从最终选中的每一天重新计算缺少的食材，按显式别名合并。每项包含规范化名称、来源名称、使用日期、食谱 ID；`quantity` 和 `unit` 均为 null。相同食材出现在三天只列一行，但保留三天的使用关系。调料也列入；不默认用户有盐或油。

未检查库存量是否够连续几天使用，也未扣减库存。精确名称/显式别名匹配无法合并所有近义或加工形态，可能保守地多列购买项。清单基于未人工核验的来源食材表，步骤可能含额外配料，实际制作前需要核对。

## 当前边界

这是午餐候选草案；候选库可能包含配菜，未保证每一餐是完整午餐。虽然目标为单人，来源份数和做法原样保留，尚未自动缩放；原食材用量缺少可靠单位，不能承诺单人克数或热量。来源总时间不等于已核验的实际耗时。没有实现忌口/过敏认证、营养目标、周末备餐安排或自然语言对话。

Python 接口：`meal_agent.planning.plan_lunches(connection, ingredients, aliases, days=3, max_minutes=None)`。组装与渲染可独立调用 `assemble_plan`、`render_plan`。购物汇总统一使用 `summarize_meals`，换菜时从最终食材表重新计算整份清单。

## 替换指定一天

用已有计划的 JSON 路径替换第二天，原计划文件保持不变：

```bash
python scripts/replace_meal.py --plan data/processed/plans/demo-three-lunches/meal-plan.json --day 2
```

上面的路径是本机已生成示例。新克隆仓库的组员需先运行规划命令，然后用自己输出目录下的 `meal-plan.json` 路径。成功时自动在 `data/processed/plans/时间戳-revised/` 保存新版 JSON 和 Markdown，也可通过 `--save-dir` 指定尚不存在的目录。无需重建索引或调用模型。

换菜保留原来的食材、天数、人数和来源时间上限，其他天的餐次记录保持相同。只替换已经安排的日期，不补填原本空缺的日期。候选排除当前菜单中的 ID、相同标题和相同食材组合；历史中换掉的菜谱 ID 也不再使用。仍只在前 50 条检索候选内选择，不保证菜系多样性，也不代表全库没有其他选择。

购物清单从新版所有餐次的原始食材名重新合并：旧菜独有种类移除，新菜独有种类加入，其他天需要的种类保留并更新使用日期。每次成功把换菜记录与新增/移除购物项追加到 `replacement_history`，可读菜单展示最近一次修改。继续换菜时，需要将 `--plan` 指向**新版 JSON**，这样才会保留修改历史。

找不到替代菜时 `status=no_alternative`，退出码 3，不创建新版文件，原菜单和清单不变。成功退出码 0；文件或输入错误退出码 2。`--json` 输出操作结果对象（status、day、message、plan、change、candidate_pool_size），其中 plan 字段才是完整计划；默认保存的 `meal-plan.json` 直接保存完整计划，可继续使用。

Python 接口：`meal_agent.replacement.replace_lunch(connection, plan, day, aliases)`。可控候选测试接口：`replace_from_candidates(plan, day, candidates, aliases)`。输入计划和候选均不被修改；已保存计划需要符合 schema 1.0 单人午餐格式。

## 验证

```bash
python -m unittest discover -s tests -v
```

测试覆盖跨日购物去重与日期、别名、不同菜选择、库存覆盖、候选不足、时间限制不放宽、原文/份数保留、过期检索标记重算、输出防覆盖，以及换菜后其他天不变、共享购物项保留、连续换菜历史和失败原计划不变。真实菜单仍需人工评估适口性、完整性和所需份量。
