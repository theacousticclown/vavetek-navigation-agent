import json
import os
import urllib.request

class StubLLM:
    def choose_tool(self, request, state):
        if 'simulate tool failure' in request.lower():
            return 'simulate_failure'
        return 'generate_routes'

class OpenAICompatibleLLM:
    def __init__(self):
        self.base = os.getenv('LLM_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
        self.model = os.getenv('LLM_MODEL', 'gpt-4o-mini')
        self.key = os.getenv('LLM_API_KEY', '')

    def choose_tool(self, request, state):
        payload = {
            'model': self.model,
            'messages': [
                {'role': 'system', 'content': 'Select exactly one tool: generate_routes or simulate_failure. Return only the tool name.'},
                {'role': 'user', 'content': json.dumps({'request': request, 'state': state})}
            ],
            'temperature': 0
        }
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            self.base+'/chat/completions',
            data=data,
            headers={'Content-Type': 'application/json', 'Authorization': 'Bearer '+self.key}
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            answer = json.loads(response.read())['choices'][0]['message']['content'].strip()
        return answer if answer in ('generate_routes', 'simulate_failure') else 'generate_routes'

def get_llm():
    provider = os.getenv('LLM_PROVIDER', 'stub').lower()
    if provider in ('openai', 'openai_compatible', 'ollama'):
        return OpenAICompatibleLLM()
    return StubLLM()
