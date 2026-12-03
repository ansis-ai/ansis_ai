# -*- coding: utf-8 -*-
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class AgentChatRequest(BaseModel):
    agent_id: int = Field(..., description="ID of the AI Virtual Agent (res.users)")
    message: str = Field(..., description="User message or prompt instruction")
    session_id: Optional[int] = Field(None, description="Optional existing session ID")
    channel_id: Optional[int] = Field(None, description="Optional Discuss channel ID")


class AgentChatResponse(BaseModel):
    success: bool = True
    session_id: int
    message: str
    status: str = "enqueued"


class ToolExecuteRequest(BaseModel):
    tool_name: str = Field(..., description="Technical code of the tool/skill to execute")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="Arguments dictionary")
    agent_id: Optional[int] = Field(None, description="Requesting AI Agent ID")
    session_id: Optional[int] = Field(None, description="Session ID")


class ToolExecuteResponse(BaseModel):
    success: bool
    result: Optional[Any] = None
    error: Optional[str] = None
    approval_required: Optional[bool] = False
    approval_id: Optional[int] = None


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., description="Search query string")
    collection_ids: Optional[List[int]] = Field(None, description="List of collection IDs to search within")
    limit: int = Field(5, description="Max number of results to return", ge=1, le=20)
    threshold: float = Field(0.3, description="Minimum cosine similarity score", ge=0.0, le=1.0)


class KnowledgeChunkItem(BaseModel):
    id: int
    title: str
    content: str
    source: Optional[str] = None
    similarity: float


class KnowledgeSearchResponse(BaseModel):
    success: bool = True
    count: int
    results: List[KnowledgeChunkItem]


class SessionMessageItem(BaseModel):
    id: int
    role: str
    content: str
    tool_call_id: Optional[str] = None
    tool_calls: Optional[Any] = None
    create_date: Optional[str] = None


class SessionHistoryResponse(BaseModel):
    success: bool = True
    session_id: int
    messages: List[SessionMessageItem]
