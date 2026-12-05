"""Agent 层（S2）：共享工具层 + LangGraph 实现。

目录约定（双实现并存架构）：
- tools.py          共享工具注册表（6 个领域工具，框架无关的纯函数）
- contracts.py      工具结果与调用轨迹契约
- langgraph_impl/   LangGraph Plan-and-Execute 实现（S2-B）
- （将来的）deepagents_impl/  另一套 Agent 实现，可直接复用 tools.py
"""
