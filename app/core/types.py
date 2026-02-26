from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
import numpy as np

@dataclass
class SkillResult:
    skill_name: str
    success: bool
    data: Dict[str, Any]
    error: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return {
            "skill": self.skill_name,
            "success": self.success,
            "data": self.data,
            "error": self.error,
            "metadata": self.metadata
        }

# Função auxiliar para limpar tipos Numpy
def sanitize_payload(obj):
    if isinstance(obj, (np.integer, np.int64)):
        return int(obj)
    elif isinstance(obj, (np.floating, np.float64)):
        return round(float(obj), 4)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, dict):
        return {k: sanitize_payload(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_payload(i) for i in obj]
    return obj