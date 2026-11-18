# Google Cloud 模型连接

## 本机已验证的配置

- 项目：`cs6120-fall-2026`
- 服务：Google Cloud 的 `aiplatform.googleapis.com`
- 模型：`gemini-3.8-flash`
- 位置：`global`
- 认证：Application Default Credentials（ADC）
- 客户端：`google-genai==3.4.0`
- 验证：Python 客户端成功返回 `OK`。连接成功不代表项目全部功能已实现，也不代表账户配额或赠金余额已核实。

## 组员在自己的电脑上配置

需要已有项目访问权限与 Google Cloud CLI。每个人使用自己的 Google 账号登录，不共享凭证文件。

```bash
gcloud auth login
gcloud config set project cs6120-fall-2026
gcloud auth application-default login
gcloud auth application-default set-quota-project cs6120-fall-2026
```

账号需要项目中的模型调用权限，例如 `roles/aiplatform.user`，以及设置 quota project 所需的 `serviceusage.services.use` 权限。遇到权限错误时请项目管理员确认，不要直接给所有组员 Owner。

激活项目独立环境后安装客户端：

```bash
python -m pip install google-genai==3.4.0 python-dotenv
```

在个人 `.env` 设置：

```dotenv
LLM_PROVIDER=vertexai
LLM_AUTH_METHOD=adc
LLM_MODEL=gemini-3.8-flash
GOOGLE_CLOUD_PROJECT=cs6120-fall-2026
GOOGLE_CLOUD_LOCATION=global
```

这条认证路径不需要 `LLM_API_KEY`，留空即可。`.env` 不会自动成为系统环境变量；连接脚本会加载项目根目录的 `.env`。

## 验证连接

```bash
python scripts/check_google_model.py
```

脚本发起一次很小的真实模型请求，可能计费；限制输出为 64 tokens、最多尝试一次。不要把它当作无费用的离线检查反复运行。只检查本地环境时执行 `python scripts/check_environment.py`。

Google 登录凭证保存在用户的 Cloud SDK 配置目录，不在项目内，不应复制到 GitHub。

## 当前边界

- 已启用模型 API，使用原有结算项目，没有新增结算账号、付款方式、虚拟机或部署服务。
- 已安装模型连接所需客户端；Streamlit、检索和数据处理的其他依赖仍需按项目进度安装。
- 未更改预算、限额或组员 IAM 权限，未核实剩余赠金和模型调用配额。
- 仓库只包含配置模板与连接脚本；每位组员仍需在本机完成登录和个人 `.env` 配置。

参考：https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/start/gcp-auth
