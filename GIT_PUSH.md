# 运行与部署知危鉴

[在线演示](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/) · [应用源码](streamlit/zhiweijian/) · [GitHub 测试状态](https://github.com/Hamis-li/zhiweijian/actions) · [云端管理](https://share.streamlit.io/)

## 已有应用

GitHub 保存代码与版本。Streamlit Community Cloud 从所选分支启动应用，并在代码变更后更新。访客使用演示网址。维护者通过管理页查看应用状态和日志。

| 配置项 | 本项目 |
| --- | --- |
| 仓库 | `Hamis-li/zhiweijian` |
| 分支 | `main` |
| Main file path | `streamlit/zhiweijian/app.py` |
| Python 依赖 | `streamlit/zhiweijian/requirements.txt` |
| 系统依赖 | 根目录 `packages.txt`，用于中文图表字形和固定数据源的备用 HTTPS 客户端 |
| 页面配置 | 根目录 `.streamlit/config.toml` |

1. 登录 [Streamlit Community Cloud](https://share.streamlit.io/)，在正确的工作区查找现有应用。若尚未连接账号，按[官方说明](https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started/connect-your-github-account)连接 GitHub 并在 GitHub 完成授权。公开演示不需要填入私人令牌。
2. 已有应用沿用原地址。核对目标仓库、分支和入口，按正常流程将通过测试的变更合入 `main`。[Community Cloud 会跟踪分支变更](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/edit-your-app)。首次唤醒和安装新依赖可能需要等待。
3. 只有在创建新实例时才需要选择 **Create app** 和 **Yup, I have an app**，填写上表三项并点击 **Deploy**。仓库根目录是工作目录，入口路径需要包含前两级目录。
4. 打开[会宁地震跟踪](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?story=huining-2026)和[郑州现场影像](https://zhiweijian-4htwmwawbylnwo4jdnfuvn.streamlit.app/?case=zhengzhou-2021&section=photos)，检查当次页面及原文链接。若演示没有更新，在管理页查看部署日志、入口和依赖安装情况。GitHub 的测试状态只反映代码检查结果。

## 本机验证

建议用 Python 3.12 创建并激活虚拟环境。在仓库根目录运行以下命令。

```bash
python -m pip install -r streamlit/zhiweijian/requirements.txt
python -m unittest discover -s streamlit/zhiweijian -v
python -m streamlit run streamlit/zhiweijian/app.py
```

本地默认地址为 [localhost:8501](http://localhost:8501/)。安装 Node.js 20 或更新版本后，测试还会运行阅读器和简报用例。应用本身无需 Node.js。可从[应用说明](streamlit/zhiweijian/README.md)查看单独测试命令。

发布前查看 `git status --short` 和 `git diff --cached --check`，只暂存本次变更。请勿提交个人报告、待审文件、口令、密钥、下载的回执或浏览器导出。图件附原站链接、作者、版本与使用条件，详见[资料与影像](docs/资料与影像.md)。
