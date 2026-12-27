# Native Linux CUDA verification (historical gate migrated from Node)

### CUDA 编译预检（不是 GPU 实测）

独立的 `CUDA compile preflight (no GPU)` 工作流使用标准 Ubuntu 24.04 CPU runner、Rust 1.92 以及 NVIDIA 官方 CUDA 13.0.2 组件归档（固定 release manifest SHA-256 和各组件 SHA-256）。不安装驱动，不启动 GPU 候选程序，不发布 GPU 包；使用 `--features cuda` 实际编译/链接，明确生成并检查 SM89/SM100/SM103 三种原生 cubin，分别对应 RTX 4090 类 Ada、B200/B300 类 Blackwell 设备。检查 ELF 的真实 NVIDIA 驱动依赖且无运行时 stub 搜索路径，并验证 CUDA 可执行文件不能以 CPU 包名发布。此预检只证明编译、链接和所列二进制架构存在，不证明模型推理、性能、显存、驱动兼容或多 GPU 实机。CUDA 驱动/库不随 CPU 压缩包分发。

#### 可选内部加密测试制品（未启用时仅编译）

仅在当前 main 手动触发 CUDA compile preflight 工作流并传入授权测试接收方的一次性 RSA 3072 位或以上公有 X.509 证书（PEM 的 base64，**永远不要提交或输入私钥**），或 main push 中新增/轮换 `ci/private-cuda-recipient.pem` 的单次授权公有证书，或用全新且从未使用过的 `ci/private-cuda-request.json` 显式绑定已有证书指纹时，编译、native cubin 检查及 CPU 包拒绝均通过后才生成内部加密制品。仅上传一次 CMS AuthEnvelopedData AES-256-GCM、RSA-OAEP SHA-256 密文的有界分片和每片相同的 transport.json，不上传明文 ELF、工具链、驱动、stub 或模型。实测 SM89/100/103 gzip 内包 454,383,674 字节，整体密文上限 480 MiB，每片最多 240 MiB、最多两片，原 CPU ZIP 256 MiB 回读限制不变。每片按原 artifact ID 和 ZIP SHA-256 独立回读逐字节核对；接收方验证分片顺序、长度和摘要、相同 transport.json、整体密文摘要，拼回唯一 candidate.cms 后才允许认证解密。通常 push/PR 检查不开启加密制品；只有上述 main 证书发生变化或新的既有证书授权请求才触发；不变的请求和历史重用请求均不再次上传。未授权接收方不会得到明文 GPU 二进制。保留 3 天，非正式 release。不得公开传递解密文件；仅在已授权隔离测试中依适用许可使用，并核对后端 SOURCE/TREE/run ID、Node SOURCE/TREE、证书指纹、密文和内包摘要、ELF SHA256 及适用许可。当接收者持有保留在授权环境中的私钥时，可使用 OpenSSL CMS 解密；先检查密文摘要，再在私有临时目录执行 `openssl cms -decrypt -binary -inform DER -in candidate.cms -recip recipient.pem -inkey recipient.key -out candidate.tar.gz`，退出码非零立即停止且不使用输出；核验内包及已列清单后才使用。加密运输成功也仅是编译候选交付，不代表 GPU 运行验收。

### 授权物理 NVIDIA GPU 验收（独立于编译预检）

`python3 scripts/test-gpu-acceptance.py` 只在明确授权的非生产 Linux x86-64 GPU 主机运行：需要实际可执行 CUDA 候选、独立获知的源码 SHA 与 ELF SHA-256、选定的单张物理 GPU UUID、现有 NVIDIA 驱动与 `nvidia-smi`，以及两份按脚本固定 SHA-256 校验的本地 GGUF。CPU 发行包不能通过 CUDA 预检；独立后端 CI 运行证据解析反例与真实 CPU ELF 拒绝，不执行 GPU 测试。不要在生产机、共享客户 GPU 或未经授权主机尝试，也不安装驱动、不自动下载权重、不使用 registry/P2P/外部 API。

```bash
python3 scripts/test-gpu-acceptance.py \
  --binary /path/to/verified-cuda-burncloud \
  --source-sha "$VERIFIED_BACKEND_SHA" --node-source-sha "$VERIFIED_NODE_SHA" --node-tree-sha "$VERIFIED_NODE_TREE" --binary-sha256 "$VERIFIED_BINARY_SHA256" \
  --gpu-uuid "$AUTHORIZED_GPU_UUID" --expected-cc 10.0 \
  --chat /path/to/pinned-smollm2.gguf --embed /path/to/pinned-all-minilm.gguf \
  --seconds 8 --authorized-nonproduction --report /path/to/new-gpu-report.json
```

RTX 4090 类设备 `--expected-cc 8.9`，B200 类 `10.0`，B300 类 `10.3`；每个实际设备单独验收，不能以其中一个证明另一种架构或多卡。脚本运行独立进程和临时模型目录，分别对两份 GGUF 进行 `num_gpu=0` 对照与明确正向层请求（`num_gpu=10000`），固定输入、60 秒保活并实际重复推理，验证源码/ELF、运行中的 `/proc/PID/exe` SHA、实际映射驱动而非 stub、模型摘要、真实文本/384 维向量、后端层数及真正 CUDA device model buffer、同 PID/选定 GPU 的 `nvidia-smi` 显存和 SM 利用率正向样本。`size_vram` 只是策略状态，不作为遥测；CPU 对照可以有 driver context 显存，不能以零显存为前提。设备遥测来源：[NVIDIA NVSMI](https://docs.nvidia.com/deploy/nvidia-smi/)。模型层数摘要本身不足以证明设备放置，必须结合 device buffer 和 PID/device 遥测。Blackwell 必须明确报告 MIG Disabled；Ada 可报告 MIG 不支持，仍必须提供同 PID 正向 SM 遥测。若驱动/MIG/短负载无法提供可归因遥测，报告 `inconclusive` 且非零退出，不冒充通过。报告不含原始驱动日志、其他进程标识或原始 GPU UUID，保留独立的测试 ELF 字节及完整已知源码/构建记录才可复用此证据。若只有编译预检或 CPU 拒绝证据，仍未达到此门槛。
