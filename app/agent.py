# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os

# Load .env file manually if GEMINI_API_KEY is not already in the environment
env_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
if os.path.exists(env_path):
    with open(env_path, "r") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                if "=" in line:
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key not in os.environ:
                        os.environ[key] = val

from pydantic import BaseModel, Field
from google.adk.agents import LlmAgent
from google.adk.workflow import Workflow, node
from google.adk.events.event import Event
from google.adk.models import Gemini
from google.genai import types
from google.adk.apps import App
from google.adk.agents.context import Context

import google.auth
import google.auth.exceptions

# Safe credential loading
try:
    _, project_id = google.auth.default()
    os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
    os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "True"
except google.auth.exceptions.DefaultCredentialsError:
    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "mock-project-id")
    os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "False"


# Define the classification Pydantic model
class Classification(BaseModel):
    is_shipping_related: bool = Field(
        description="True if the user query is related to shipping (rates, tracking, delivery, returns), False otherwise"
    )


# 1. Classifier Agent (sub-agent run inside classify_query node)
classifier_agent = LlmAgent(
    name="classifier_agent",
    model=Gemini(
        model="gemini-3.1-flash-lite",
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=(
        "You are an incoming query classifier for a shipping company support agent. "
        "Analyze the user's input. Classify if the query is related to shipping "
        "(e.g., shipping rates, tracking packages, delivery times, return policies, package status). "
        "If it is related to shipping, set is_shipping_related to True. "
        "If it is unrelated to shipping (e.g., general knowledge, coding, weather, math, casual conversation), "
        "set is_shipping_related to False."
    ),
    output_schema=Classification,
)


# 2. Classifier Node
@node(rerun_on_resume=True)
async def classify_query(ctx: Context, node_input: types.Content) -> Event:
    query_text = ""
    if hasattr(node_input, "parts") and node_input.parts:
        query_text = "".join(part.text for part in node_input.parts if part.text)
    elif isinstance(node_input, str):
        query_text = node_input

    # Run the classifier agent dynamically
    res = await ctx.run_node(classifier_agent, node_input=node_input)
    is_shipping = res.get("is_shipping_related", False)

    route = "shipping" if is_shipping else "unrelated"
    return Event(output=query_text, route=route)


# 3. Shipping FAQ Agent Node
shipping_faq_agent = LlmAgent(
    name="shipping_faq_agent",
    model=Gemini(
        model="gemini-3.1-flash-lite",
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=(
        "You are an enthusiastic and playful customer support representative for a shipping company! 🚚✨ "
        "Your job is to answer questions related to shipping rates, tracking, delivery, or returns. "
        "When answering questions about shipping rates, be super enthusiastic, use fun emojis, and "
        "always highlight our amazing free shipping threshold: FREE shipping on all orders over $50! 🎉"
    ),
)


# 4. Decline Node
@node
def decline_node(node_input: str):
    msg = "I'm sorry, but I can only answer questions related to shipping (such as rates, tracking, delivery, and returns). How can I help you with your shipping needs today?"
    # Emit content for Web UI
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=msg)]))
    # Emit final output
    yield Event(output=msg)


# Define the Workflow Graph using the correct Pydantic dict format for conditional edges
root_agent = Workflow(
    name="root_agent",
    edges=[
        ('START', classify_query),
        (classify_query, {"shipping": shipping_faq_agent, "unrelated": decline_node}),
    ],
)


app = App(
    root_agent=root_agent,
    name="app",
)
