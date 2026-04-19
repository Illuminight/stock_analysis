import time
import hmac
import hashlib
import requests
import logging
from urllib.parse import urlencode

logger = logging.getLogger(__name__)

class BinanceAPIClient:
    """Cliente HTTP para Binance REST API com assiantura HMAC SHA256."""
    
    BASE_URL = 'https://api.binance.com'

    def __init__(self, api_key: str, api_secret: str, recv_window: int = 60000):
        self.api_key = api_key
        self.api_secret = api_secret.encode('utf-8')
        self.recv_window = recv_window
        self.session = requests.Session()
        self.session.headers.update({
            'X-MBX-APIKEY': self.api_key
        })

    def _sign(self, query_string: str) -> str:
        return hmac.new(
            self.api_secret,
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()

    def get(self, endpoint: str, params: dict = None) -> list | dict | None:
        """Faz requisição GET assinada."""
        if not params:
            params = {}
            
        params['recvWindow'] = self.recv_window
        params['timestamp'] = int(time.time() * 1000)
        
        query_string = urlencode(params)
        signature = self._sign(query_string)
        
        url = f"{self.BASE_URL}{endpoint}?{query_string}&signature={signature}"
        
        try:
            resp = self.session.get(url, timeout=30)
            if resp.status_code == 429: # Rate limit
                retry_after = int(resp.headers.get("Retry-After", 60))
                logger.warning(f"Rate limit exceeded. Waiting {retry_after}s...")
                time.sleep(retry_after)
                return self.get(endpoint, params)
                
            resp.raise_for_status()
            data = resp.json()
            
            # API da Binance costuma retornar os dados diretamente na raiz
            return data
            
        except requests.exceptions.HTTPError as err:
            logger.error(f"Erro HTTP {err.response.status_code} na API da Binance: {err.response.text}")
            raise
        except requests.exceptions.RequestException as err:
            logger.error(f"Erro RequestException na API da Binance: {err}")
            raise
