# Meal Planning Agent

四人课程项目。当前阶段只建立项目结构、独立 Python 环境和环境检查；尚未实现网页或模型调用。

## 本地开始

在此项目目录运行（已为本机创建 `.venv`）：

```sh
source .venv/bin/activate
python scripts/check_environment.py
```

其他组员首次使用时先执行 `python3 -m venv .venv`。建议团队先统一 Python 3.12；Windows 的激活路径为 `.venv\Scripts\activate`。

依赖尚未安装。准备好网络后，在已激活的环境中执行：

```sh
python -m pip install -r requirements.txt
```

`requirements.txt` 是初始依赖清单，未固定版本，也没有完成安装兼容性验证。首次安装和实际运行通过后，再固定版本供团队复现。向量检索相关依赖单独放在 `requirements-retrieval.txt`，不需要一开始就下载模型。

## 模型配置

选定模型服务后，将 `.env.example` 复制成 `.env`，在本地填写 `LLM_PROVIDER`、`LLM_API_KEY` 和 `LLM_MODEL`。此文件目前是配置约定，尚未实现 API 适配器。API Key 不要发到聊天里或提交到 Git。

本地食谱清洗不需要模型 Key。直接读取已下载的 USDA 数据也不需要 USDA API Key；后续调用在线 USDA API 时才配置。

## 数据

项目与已下载数据均已放在桌面项目文件夹中。`.env` 与 `.env.example` 使用相对于项目根目录的数据路径：

- `data/raw/diet-data-check/recipes.parquet`
- `data/raw/diet-data-check/usda_sample.zip`

其他组员需自行取得数据并放到对应目录，或修改本机 `.env` 路径。原始数据未纳入 Git，当前并未自动下载或同步。

来源：

- https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews
- https://fdc.nal.usda.gov/download-datasets/

精确规划前需要核验单位、份数、食材用量对应和营养口径。

## 目录

```text
src/meal_agent/  后续放入对话、检索、规划与检查模块
scripts/        数据与环境辅助工具
data/raw/       原始数据（不提交到 Git）
data/processed/ 清洗数据（不提交到 Git）
data/verified/  经核验的结构化规划食谱
indexes/        检索索引（不提交到 Git）
docs/           接口约定和开发说明
```

Docker、Node.js 和 GPU 均不是当前本地原型的前置条件。Docker 可在后续部署阶段配置。

下一步：确认模型服务；核验一小批午餐食谱；统一需求、库存与食谱数据格式；实现关键词检索和三天午餐闭环。

数据目录 `data/raw/diet-data-check/` 同时保留原下载包、已解压食谱、USDA 数据及之前的核验文件。
