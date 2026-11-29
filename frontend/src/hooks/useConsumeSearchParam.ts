import { useEffect, useLayoutEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";

/** 일회성 딥링크 파라미터(`?date=`, `?recurring=` 등)를 읽어 처리한 뒤 URL에서 지운다(replace — 뒤로가기에
 * 남지 않음). 값이 바뀔 때마다 한 번씩 `onValue`를 부르고, 값이 없으면 아무것도 하지 않는다. 처리할 수 없는 값도
 * 지운다(남겨 두면 새로고침마다 같은 잘못된 링크를 다시 읽는다). `onValue`는 최신 렌더의 것을 쓴다.
 *
 * `companions`는 `name`과 함께 오는 보조 파라미터(예: `?category=` 옆의 `?month=`)다 — 값을 `onValue`의 두 번째
 * 인자로 넘기고 같은 replace로 함께 지운다. 소비 훅을 파라미터마다 따로 두면 같은 틱의 두 replace가 서로의
 * 삭제를 덮어써 하나가 URL에 남는다. */
export function useConsumeSearchParam(
  name: string,
  onValue: (value: string, companions: Record<string, string | null>) => void,
  companions: readonly string[] = [],
) {
  const [searchParams, setSearchParams] = useSearchParams();
  const value = searchParams.get(name);
  const onValueRef = useRef(onValue);
  const setSearchParamsRef = useRef(setSearchParams);
  useLayoutEffect(() => {
    onValueRef.current = onValue;
    setSearchParamsRef.current = setSearchParams;
  });

  const companionsRef = useRef(companions);
  const searchParamsRef = useRef(searchParams);
  useLayoutEffect(() => {
    companionsRef.current = companions;
    searchParamsRef.current = searchParams;
  });

  useEffect(() => {
    if (value === null) return;
    const names = companionsRef.current;
    onValueRef.current(value, Object.fromEntries(names.map((n) => [n, searchParamsRef.current.get(n)])));
    setSearchParamsRef.current(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.delete(name);
        for (const n of names) next.delete(n);
        return next;
      },
      { replace: true },
    );
  }, [name, value]);
}
