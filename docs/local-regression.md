# 后端开发时的定向回归

使用已安装后端依赖的 Python 3.12 环境。以下示例从仓库根目录运行。在 backend/ 内调用时改用 python local_regression.py，工具始终按脚本位置定位仓库。输出的 pytest 命令一律从仓库根目录执行。工具只打印建议，退出 0 也不表示测试通过。

```sh
python backend/local_regression.py
python backend/local_regression.py --base 247464091b86d381759c784caa5446afc817d08a
python backend/local_regression.py --module schedule-page
python backend/local_regression.py --paths backend/app/task_router.py backend/tests/test_task_router.py
python backend/local_regression.py --help
```

默认读取 Git 工作树相对 HEAD 的暂存、未暂存和非忽略的未跟踪路径，不含已提交差异。候选分支请用 --base 指定本地已有的完整 40 位提交 SHA（示例值按实际基线替换），将基线到 HEAD 的净差异路径与上述工作树路径取并集。重命名考虑两端，不联网补取对象。所选范围无改动时不给局部建议。

--module 和 --paths 仅分析指定模块或所列路径（仓库相对路径，使用正斜线），不检查工作树，不能与 --base 混用。模块清单见帮助，精确映射见脚本 GROUPS。

未知模块、未知路径（包括共享 app.js 和 Android 源码）、混合模块、缺少映射测试、基线无效或读取 Git 失败时，退出 2 并建议完整 QA，列出全量后端命令。参数语法错误也退出 2，显示用法。局部结果只提供开发反馈，无法推断间接依赖。按改动范围另做 Android、Web 等验证。正式 CI、沙箱镜像构建、全量复跑与发布门禁照旧，详见 .github/workflows/tests.yml 和 AGENTS.md。

维护映射时让每个路径只属于一组，保留明确关联的测试。从根目录运行 `python -m pytest backend/tests/test_local_regression.py -q`，或在 backend/ 下运行 `python -m pytest tests/test_local_regression.py -q`。自测使用临时 Git 仓库，随 backend/tests/ 自动收集。
