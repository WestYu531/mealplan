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

