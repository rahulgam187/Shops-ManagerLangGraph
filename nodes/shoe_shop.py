from opentelemetry import trace
from state import AgentState
from nodes.shop_utils import run_shop_check

tracer = trace.get_tracer(__name__)

def shoe_shop_node(state: AgentState) -> dict:
    with tracer.start_as_current_span("shoe_shop_node"):
        return run_shop_check("Shoe Shop", state)
