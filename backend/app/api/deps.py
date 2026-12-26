from typing import Annotated

from fastapi import Depends

from app.llm.base import LLMProvider
from app.llm.factory import get_llm_provider

LLMDep = Annotated[LLMProvider, Depends(get_llm_provider)]
