# Scenario Studio

用自然语言生成自动驾驶仿真测试输入。网页和 Python CLI 共用一条流程：从 ALKS、Euro NCAP 和自定义场景库检索示例，调用本地或云端模型生成成对的 OpenSCENARIO / OpenDRIVE 文件，通过两个 stdio MCP 服务验证 XML 和运行 esmini，最后从 OSI GroundTruth 检查实际发生的行为。接受后可下载两份 XML 和轨迹，并用 esmini 原生窗口回放同一次运行的记录。

## 本机快速开始

需要 macOS 或 Ubuntu、Python 3.11+、Git、curl、unzip，以及运行中的 Ollama。Ubuntu x86-64 的原生 esmini 还需要 libgl1、libxrandr2、libxinerama1 和 libfontconfig1。Apple Silicon 可直接运行 macOS release。

```bash
ollama pull qwen2.5-coder:3b
bash scripts/bootstrap.sh
source .venv/bin/activate
STUDIO_NATIVE_REPLAY=1 scenario-studio web
```

打开 <http://127.0.0.1:8000>，输入 examples/cut-in.txt 的描述，选择验收阈值并运行。结果包含模型分数、实测证据、格式版本和检索来源。**Open in esmini** 使用本次仿真生成的 DAT 记录。原生网页进程需运行在当前用户的图形桌面。数据保存在当前目录的 .studio，第三方资源在 .runtime。首次安装会下载两个语料库、固定提交的 XSD / OSI 绑定和 esmini 3.12.2 演示包。

```bash
scenario-studio generate "$(cat examples/cut-in.txt)"
scenario-studio search '右侧车辆 cut in'
scenario-studio index /path/to/my/scenarios --source my-lab
scenario-studio validate scenario.xosc road.xodr
scenario-studio simulate scenario.xosc road.xodr --prompt '两辆车跟驰'
scenario-studio analyze trace.osi road.xodr
```

## 验收规则和支持范围

生成目标为 **OpenSCENARIO XML 1.2 / OpenDRIVE 1.7**。esmini 3.12.2 声明支持 OSC 1.0–1.4、ODR 1.4–1.9 中的部分功能。首版固定使用 release 源码中对应的 ASAM XSD，执行独立双文件配置，随后用模拟器实跑。用户给出的最新规范是 [OpenSCENARIO 1.4](https://publications.pages.asam.net/standards/ASAM_OpenSCENARIO/ASAM_OpenSCENARIO_XML/v1.4.0/index.html) 和 [OpenDRIVE 1.9](https://publications.pages.asam.net/standards/ASAM_OpenDRIVE/ASAM_OpenDRIVE_Specification/v1.9.0/specification/index.html)。[esmini 支持范围](https://github.com/esmini/esmini/blob/v3.12.2/README.md)

首版验证直路上的并道、跟驰和自由行驶，检查交通车辆数量、类型、初始相对位置、ego 速度、双向车道数和轻微减速。标准高速公路场景使用模型填写参数的 XML 工具，其他场景允许模型输出完整 XML。生成范围大于自动语义检测范围。复杂路口、换道过程中 ego 同时转弯、碰撞时刻等需求需要增加对应的分析器。当前场景库提供参考片段，生成的场景不构成 ALKS 或 NCAP 认证。

明确要求的内置指标必须全部通过，模型分数必须**严格大于**用户阈值。阈值默认为 80。失败时把错误和前次草案交回模型修复，每次使用独立目录。模型可能误读描述或证据，可在网页查看提取的要求与实际数值。默认仿真墙钟超时 45 秒，模型 HTTP 超时 180 秒，最多生成 3 次。

## 模型配置

本地连接默认为 Ollama 的 OpenAI 兼容接口。云端连接由服务器操作员配置，密钥仅在后端读取。生成和评分需要支持结构化 JSON 输出的 chat completions 模型。

```bash
export STUDIO_MODEL_URL=https://your-model-endpoint.example/v1
export STUDIO_MODEL=your-model-name
read -rs STUDIO_API_KEY && export STUDIO_API_KEY
scenario-studio web
```

仅支持 JSON object 模式的供应商可设置 STUDIO_JSON_MODE=object，输出仍须通过 Pydantic 校验。STUDIO_RUNTIME、STUDIO_DATA、ESMINI_BIN 可指定绝对路径。STUDIO_ATTEMPTS 可设 1–20，STUDIO_SIM_TIMEOUT 按秒配置。运行环境配置应在启动 CLI 或网页前设置。

## Docker Desktop、k3s 与云端

安装 Docker Desktop、k3d 和 kubectl，启动 Docker Desktop 和本机 Ollama，然后运行：

```bash
bash deploy/k3d.sh
```

打开 <http://127.0.0.1:8080>。脚本构建本机架构镜像、创建独立 k3d 集群、导入镜像、初始化语料数据库并转发网页端口。回放在访问者桌面进行。安装一次启动器，绑定所信任的网页服务：

```bash
.venv/bin/python scripts/install-launcher.py --origin http://127.0.0.1:8080 \
  --esmini "$PWD/.runtime/mac/esmini-demo/bin/esmini"
```

Linux 桌面使用 .runtime/linux 对应路径。正式部署时，将 origin 改为 HTTPS 站点。启动器从该站点取回记录和地图，URI 仅携带 run ID。浏览器首次使用可能提示允许打开应用。云端镜像、Secret、存储和访问配置见 [部署模块](deploy/README.md)。

## 模块与扩展

- [生成代理](studio/agent/README.md) 管理模型、两种生成方式、反馈循环和验收。
- [检索库](studio/retrieval/README.md) 建立 SQLite 稀疏向量与 FTS5 索引。
- [XML 验证器](studio/validation/README.md) 检查语法、XSD 和双文件约束。
- [仿真与分析](studio/simulation/README.md) 提供模拟器和流式 OSI 分析器扩展接口。
- [网页工作台](studio/web/README.md) 提供进度、产物 API 和回放入口。

## 测试与贡献

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8080
```

单元和接口测试使用临时目录。仿真集成测试实际运行三种行为，需要先执行 bootstrap。端到端验收使用真实模型，检查用户描述中的已知条件、严格分数门槛和四个下载文件。开发者应提交可复现的失败用例，保持 CLI 和 MCP 的行为一致，使用类型明确的输入输出，提交信息遵循 Conventional Commits，如 `feat(simulation): add headway analyzer`。代码使用 Ruff 格式化和静态检查。

本仓库沿用 MPL-2.0。拉取的第三方文件保留各自的声明和许可证。来源包括 [ALKS](https://github.com/openMSL/sl-3-1-osc-alks-scenarios)、[Euro NCAP](https://github.com/vectorgrp/OSC-NCAP-scenarios)、[esmini 3.12.2](https://github.com/esmini/esmini/releases/tag/v3.12.2)、[OSI protobuf](https://github.com/OpenSimulationInterface/open-simulation-interface) 和 [OSI Python](https://github.com/OpenSimulationInterface/osi-python)。解码使用与指定 esmini release 配套的 Python protobuf 绑定。

已有运行环境时，可用 `bash scripts/local.sh native` 启动模型和原生网页，或用 `bash scripts/local.sh k3d` 启动模型并部署到本地集群。脚本支持 PATH 中的 Ollama 和本次 Mac 验收放在 .runtime 中的项目专用安装。使用云端模型时会跳过本地模型启动。
