"""약관 검색 MCP 서버 (헤드리스 Claude Code 가 function calling 으로 부르는 도구).

  python chatbot/mcp_server.py            # http://127.0.0.1:8765/mcp
헤드리스 챗봇은 질문마다 새 claude 프로세스를 띄우므로, 검색 모델(bge-m3, ko-reranker)을 매번 올리지 않도록
이 서버를 한 번 띄워 두고 HTTP 로 붙는다. (headless.py 가 서버가 없으면 자동으로 띄움)

캐시 2단계
- 검색 결과 캐시: (query, section) -> 결과 문자열 (메모리 LRU). 같은 검색을 반복해도 GPU 계산 없음
- 리랭커 점수 캐시: cache/rerank_chat.json (engine.py, 디스크 영구)
"""
import os
import sys
from collections import OrderedDict
from typing import Literal

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from engine import PolicyRetriever  # noqa: E402

HOST, PORT = "127.0.0.1", int(os.environ.get("POLICY_MCP_PORT", "8765"))

retriever = PolicyRetriever()
Section = Literal[tuple(["자동"] + retriever.section_names)]  # 실제 섹션 이름만 고를 수 있게
_cache: OrderedDict = OrderedDict()
CACHE_SIZE = 512

server = MCPServer(name="policy", instructions="ThePride신한우리아이치아보험PlusⅢ 약관 검색 도구")


def format_hits(hits):
    out = []
    for h in hits:
        pg = ",".join(map(str, h.get("pages", [])))
        out.append(f"<passage chunk_id=\"{h['id']}\" section=\"{h['section']}\" title=\"{h['title']}\" "
                   f"pages=\"{pg}\">\n{h['text']}\n</passage>")
    return "\n".join(out) or "검색 결과 없음"


@server.tool(structured_output=False, description="보험 약관에서 질문과 관련된 passage(약 500자) 상위 5개를 찾는다. 결과마다 chunk_id, 섹션, "
                         "조항 제목, 쪽 번호, 원문이 나온다. query 는 대화 맥락 없이도 뜻이 통하는 완결된 문장으로 쓴다"
                         "(대명사·생략을 실제 특약명/담보명으로 풀어 쓸 것). section 은 특정 특약/별첨 질문이 아니면 '자동'.")
def search_policy(query: str, section: Section = "자동") -> str:
    query = query.strip()
    if not query:
        return "오류: query 가 비어 있습니다."
    key = (query, section)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    hits = retriever.search(query, None if section == "자동" else section)
    text = format_hits(hits)
    _cache[key] = text
    if len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)
    return text


@server.tool(structured_output=False, description="search_policy 결과의 chunk_id 가 속한 조항 전체 원문을 읽는다. "
                         "passage 가 잘려 답의 앞뒤 문장/항이 필요할 때만 쓴다.")
def read_clause(chunk_id: str) -> str:
    cl = retriever.read_clause(chunk_id.strip())
    if cl is None:
        return f"오류: chunk_id '{chunk_id}' 가 없습니다. search_policy 결과의 id 를 쓰세요."
    return f"<clause chunk_id=\"{cl['chunk_id']}\" section=\"{cl['section']}\" title=\"{cl['title']}\">\n{cl['text']}\n</clause>"


if __name__ == "__main__":
    print(f"policy MCP server: http://{HOST}:{PORT}/mcp", flush=True)
    try:
        server.run("streamable-http", host=HOST, port=PORT, streamable_http_path="/mcp")
    finally:
        retriever.save()
