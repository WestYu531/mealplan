# MealPlan — 饮食规划与备餐 Agent

CS 6120 Natural Language Processing 四人课程项目。

通过对话了解用户的食材库存、饮食偏好、营养目标和时间安排，检索真实食谱，生成可修改的多日饮食与备餐计划。

> 当前状态：项目初始化。仓库已包含目录结构、依赖清单、配置模板和环境检查脚本；聊天网页、模型调用、食谱检索及规划功能尚未实现。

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

- **LLM**：理解需求、提出澄清问题、组织工具调用和解释结果；服务商及模型待确定。
- **检索**：先实现关键词检索，后续比较向量或混合检索；可选使用 Sentence Transformers 和 FAISS。
- **Python 工具**：处理份量、营养估算、食材需求与约束，避免由模型直接编造数值。
- **Streamlit**：计划用于对话与结果展示，当前尚无网页入口。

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
python3 -m venv .venv
source .venv/bin/activate
```

Windows PowerShell 使用 `py -3.12 -m venv .venv` 创建环境，再运行 `.venv\Scripts\Activate.ps1` 激活。

### 2. 安装依赖

```bash
python -m pip install -r requirements.txt
```

需要向量检索时再安装可选依赖：

```bash
python -m pip install -r requirements-retrieval.txt
```

当前依赖清单未固定版本，尚未完成安装兼容性验证；首次集成通过后再固定版本。

### 3. 配置本地文件

首次配置时，将 `.env.example` 复制为 `.env`；已有 `.env` 时保留其中设置，不要覆盖。

| 配置项 | 用途 |
| --- | --- |
| `LLM_PROVIDER` | 后续接入的模型服务商 |
| `LLM_MODEL` | 模型名称 |
| `LLM_API_KEY` | 模型调用凭证，留在本机 |
| `RECIPE_DATA_PATH` | 食谱 Parquet 文件位置 |
| `USDA_DATA_PATH` | USDA 数据压缩包位置 |
| `USDA_API_KEY` | 仅后续在线访问 USDA API 时需要；本地文件读取无需配置 |

这些是项目当前的配置约定，模型服务适配器尚未实现。不要将 `.env` 或真实 API Key 提交到仓库。

### 4. 放置数据并检查环境

默认数据路径相对于项目根目录：

```text
data/raw/diet-data-check/recipes.parquet
data/raw/diet-data-check/usda_sample.zip
```

从 Food.com 数据页面获取 `recipes.parquet`；从 USDA 下载相应数据包。使用其他位置或文件名时修改 `.env`。详细说明见 [data/README.md](data/README.md)。

```bash
python scripts/check_environment.py
```

脚本报告 Python 环境、依赖版本、配置是否填写及数据路径是否存在，不输出 Key 值。依赖未安装或数据未下载时会显示缺失；它不是菜单功能测试，也不会自动安装或下载内容。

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
├── src/meal_agent/       # 待开发：对话、检索、规划与检查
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

