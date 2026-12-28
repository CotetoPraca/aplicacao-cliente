import os
import sys
import yaml

from typing import Any, Optional, Dict

from utils.custom_logger import CustomLogger

class ConfigLoader:
    _config: Dict[str, Any] = {}

    @staticmethod
    def _config_path() -> str:
        base_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
        return os.path.join(base_dir, "config.yml")

    @staticmethod
    def _load() -> None:
        path = ConfigLoader._config_path()

        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
                ConfigLoader._config = loaded if isinstance(loaded, dict) else {}
        
        except FileNotFoundError:
            CustomLogger.error("Não foi possível encontrar o arquivo config.yml. Carregando valores default.")
            ConfigLoader._config = {}

        except Exception as e:
            CustomLogger.error(f"Erro ao carregar configuração: {e}.")
            sys.exit(1)
        
    
    @staticmethod
    def get(key: str, default: Any = None) -> Any:
        if not ConfigLoader._config:
            ConfigLoader._load()
        
        value: Any = ConfigLoader._config

        for part in key.split("."):
            if not isinstance(value, dict):
                return default
            
            value = value.get(part)
            
            if value is None:
                return default
        
        return value