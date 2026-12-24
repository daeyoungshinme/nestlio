"""화면 응답 하나를 만드는 동안 같은 조회를 한 번만 — 홈(`dashboard_service.build`·`bootstrap`)은 코칭·통장 구성·저축
페이스가 같은 달의 같은 값(저축 계획 합계·상품 목록·가구 설정·사용자 목록)을 각자 다시 읽어 한 요청에 쿼리가 30번 가까이
돌았다(`tests/test_query_budget.py`).

- `@memoized`를 붙인 함수는 `scope()` 안에서만 결과를 기억한다(키 = 함수 + `db` 세션 + 나머지 인자). 밖에서는 그냥 부른다
  — 저장·예약 잡처럼 쓰고 다시 읽는 흐름에 낡은 값이 끼지 않게, 범위는 **읽기만 하는** 응답 조립 함수에만 연다(`@scoped`).
- 키는 시그니처로 맞춘 인자라 기본값을 생략하든 적든, 위치로 넘기든 이름으로 넘기든 같은 호출이면 같은 키다(코칭과 예산이
  같은 평균을 서로 다른 꼴로 불러 두 번 읽었다). dict·list 인자는 내용으로 키를 만들고, 그래도 해시가 안 되는 인자면 기억하지
  않고 그냥 부른다.
- 결과가 list·dict면 얕은 복사로 돌려준다 — 받은 쪽이 목록을 거르거나 키를 더해도 다른 호출자의 값이 바뀌지 않게.
  안의 ORM 객체·중첩 dict는 같은 것이므로 고치지 않는다(지금 붙인 함수의 호출자는 읽기만 한다).
- 범위 안에서 값을 저장하는 함수는 `clear()`를 불러 기억을 비운다(지금은 가구 설정 저장 `user_setting_service`).
- 서비스를 import하지 않는 말단 모듈이다."""

import copy
import functools
import inspect
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_cache: ContextVar[dict | None] = ContextVar("request_cache", default=None)


@contextmanager
def scope() -> Iterator[None]:
    """안에서 부른 `@memoized` 함수의 결과를 기억한다. 이미 열린 범위 안이면 그 범위를 그대로 쓴다."""
    if _cache.get() is not None:
        yield
        return
    token = _cache.set({})
    try:
        yield
    finally:
        _cache.reset(token)


def active() -> bool:
    """`scope()` 안인지 — 범위 안에서만 한 번에 읽어 두는 편이 나은 조회(가구 설정 전체)가 고른다."""
    return _cache.get() is not None


def clear() -> None:
    """범위 안에서 기억한 값을 모두 버린다 — 범위 안에서 DB에 쓴 뒤 다시 읽을 때 낡은 값을 주지 않게."""
    cache = _cache.get()
    if cache is not None:
        cache.clear()


def scoped[F: Callable[..., Any]](fn: F) -> F:
    """함수 전체를 `scope()`로 감싼다 — 읽기만 하는 응답 조립 함수에 붙인다."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with scope():
            return fn(*args, **kwargs)

    return wrapper  # type: ignore[return-value]


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return tuple(sorted((k, _freeze(v)) for k, v in value.items()))
    if isinstance(value, list | tuple):
        return tuple(_freeze(v) for v in value)
    return value


def memoized[F: Callable[..., Any]](fn: F) -> F:
    """`scope()` 안에서 같은 인자로 다시 부르면 저장한 결과를 준다. 첫 인자는 `db` 세션이어야 한다."""
    signature = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(db, *args, **kwargs):
        cache = _cache.get()
        if cache is None:
            return fn(db, *args, **kwargs)
        bound = signature.bind(db, *args, **kwargs)
        bound.apply_defaults()
        arguments = tuple((name, _freeze(value)) for name, value in list(bound.arguments.items())[1:])
        key = (fn.__module__, fn.__qualname__, id(db), arguments)
        try:
            hash(key)
        except TypeError:
            return fn(db, *args, **kwargs)
        if key not in cache:
            cache[key] = fn(db, *args, **kwargs)
        result = cache[key]
        return copy.copy(result) if isinstance(result, list | dict) else result

    return wrapper  # type: ignore[return-value]
