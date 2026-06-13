"""全局单例模式工具"""
from typing import Dict, Any
from threading import Lock

_instances: Dict[type, Any] = {}
_lock = Lock()

def singleton(cls):
    original_new = cls.__new__
    def _new(clz, *a, **kw):
        with _lock:
            if clz not in _instances:
                _instances[clz] = super(clz,clz).__new__(clz) if original_new is object.__new__ else original_new(clz)
            return _instances[clz]
    def _init(self,*a,**kw):
        if not getattr(self,'_si',False):
            cls.__init__(self,*a,**kw)
            self._si = True
    cls.__new__ = staticmethod(_new)
    cls.__init__ = _init
    return cls
