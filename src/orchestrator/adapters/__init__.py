from orchestrator.adapters.acp_adapter import ACPAdapter
from orchestrator.adapters.cli_adapter import BaseAdapter, CLIAdapter

__all__ = ["BaseAdapter", "CLIAdapter", "ACPAdapter", "create_adapter"]


def create_adapter(transport: str) -> BaseAdapter:
    """根据 transport 类型创建对应的 adapter。"""
    if transport == "acp":
        return ACPAdapter()
    elif transport == "cli":
        return CLIAdapter()
    else:
        raise ValueError(f"Unknown transport: {transport}")
