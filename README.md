# 面试备战助手 | 多 Agent 模拟面试与 RAG 复盘

针对目标岗位制定学习计划，选择自己的 PDF 作为模拟面试资料。面试结束后，逐题核对回答遗漏、资料原文和页码，再把薄弱点加入下一版练习计划。

## 体验流程

1. 输入目标岗位和可用时间，确认学习计划草稿。
2. 上传一份带文本层的 PDF，等待入库成功，在创建面试时勾选这份资料。
3. 回答主问题和追问，结束面试，在有引用的反馈中核对文件名、页码及原文。
4. 根据薄弱点调整计划，查看有资料支持的补强练习，确认后保存新版本。

## Docker 快速启动

安装 Docker Desktop 并启动 Linux 容器，或在 Linux 上安装 Docker Engine 和 Compose v2。Windows 用户可直接双击 `start.bat`，首次按提示填写配置，保存并关闭记事本。也可以在 PowerShell 手动执行以下步骤。

### 1. 获取源码

```powershell
git clone https://github.com/drewill/multi-agent.git
cd multi-agent
```

已下载源码的用户直接进入包含 `compose.yaml` 的目录。

### 2. 配置模型

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

| 变量 | 填写内容 |
| --- | --- |
| `DEEPSEEK_FLASH_KEY` | 你的模型服务 API Key，仅存于本地 |
| `DEEPSEEK_FLASH_URL` | 服务商提供的 OpenAI 兼容基础地址 |
| `CHAT_MODEL` | 账号可用的模型 ID，需支持工具调用和结构化输出 |
| `RAG_EMBED_MODEL` | 默认使用 BAAI/bge-small-zh-v1.5，在 CPU 上运行 |
| `RAG_CHROMA_DIR` | 默认 data/interview_chroma，放在持久化卷内 |

模型请求默认带有关闭思考模式的 thinking 参数。切换到其他服务时，请检查 [模型配置](model_config.py) 中的 extra_body 是否兼容。

### 3. 构建并运行

```powershell
docker compose up -d --build --wait
docker compose ps
```

打开 [面试备战助手](http://127.0.0.1:8000/) 或 [API 文档](http://127.0.0.1:8000/docs)。[健康检查](http://127.0.0.1:8000/healthz) 返回 `{"status":"ok"}` 表示 Web 服务已启动。请按上面的体验流程验证模型调用、PDF 入库和引用复盘。

首次构建需要下载基础镜像、npm 资源和 Python 依赖。Vue、Element Plus 和 Axios 会打包进镜像。首次使用 PDF 时会下载嵌入模型。若无法连接 Hugging Face，可将完整模型放到项目下的 embed 目录，在 compose.yaml 的 interview.volumes 列表加入 `- ./embed:/app/embed:ro`，并将 .env 的 RAG_EMBED_MODEL 改成 /app/embed。更换嵌入模型后应使用新的向量库目录并重新入库。

### 常用命令

| 用途 | 命令 |
| --- | --- |
| 查看日志 | `docker compose logs -f interview` |
| 停止并保留数据 | `docker compose down` |
| 重新启动或应用新配置 | `docker compose up -d` |
| 导出本地镜像 | `docker save -o multi-agent.tar multi-agent:local` |

Compose 将 SQLite、Chroma 和模型缓存分别保存在 records、vectors 和 models 命名卷中。执行 `docker compose down -v` 会删除这些卷。导出的镜像需要另外提供本地 .env 和 compose.yaml，运行数据仍保存在原机器的卷中。

## Python 本地启动（可选）

建议使用 Python 3.11。以下命令在包含 main.py 的目录中用 Windows PowerShell 执行。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

将 DEEPSEEK_FLASH_KEY 和 DEEPSEEK_FLASH_URL 填为自己的密钥及 OpenAI 兼容 API 基础地址。服务需支持工具调用和结构化输出。模型名通过 .env 中的 CHAT_MODEL 配置，默认使用 deepseek-flash，请按实际服务核对。RAG_EMBED_MODEL 可填 Hugging Face 模型名或本地模型目录。首次使用在线模型名时需联网下载，示例使用中文向量模型。切换向量模型时请换用新的 RAG_CHROMA_DIR 并重新入库。

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

打开 http://127.0.0.1:8000 ，接口文档位于 /docs。Vue 3、Element Plus 和 Axios 通过 unpkg 加载，浏览器需要能访问该站点。

## 技术实现

- **任务编排**：协调 Agent 按意图调用规划或复盘工具。FastAPI 管理面试状态，SQLite 保存计划、任务和问答历史。
- **混合检索**：按本场选中的文档限制候选范围，使用 jieba 分词、BM25Plus 和 Chroma 召回，再用 RRF 合并两路排名。实现见 [retrieval_service.py](services/retrieval_service.py)。
- **引用校验**：后端按题号和片段 ID 校验评估结果，过滤跨题和重复引用，使用保存的来源生成练习。实现见 [interview_sources.py](services/interview_sources.py)。

## 数据与使用范围

本项目用于本地单用户演示。SQLite 位于 database/data，向量库默认位于 data/interview_chroma。模型调用可能将回答及检索到的资料片段发送至配置的模型服务。请用可供演示的资料测试，私有配置保存在本地 .env。
