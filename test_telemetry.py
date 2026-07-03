import sys
import agent
from opentelemetry import trace
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, ConsoleSpanExporter

# Add ConsoleSpanExporter to the existing provider so we can see the traces
console_processor = SimpleSpanProcessor(ConsoleSpanExporter())
provider = trace.get_tracer_provider()
provider.add_span_processor(console_processor)

# Override sys.argv to simulate a standalone query
sys.argv = ["agent.py", "What time does shoe shop open?"]
print("Running ShoeShop Agent standalone with Console Telemetry...\n")
agent.main()
