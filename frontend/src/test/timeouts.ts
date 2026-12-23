/** lazy 청크(자산 섹션·연간 계획 등)를 기다리는 findBy* 대기 시간. 기본 1초·이전의 3초는 전체 실행(186개 파일 병렬)
 * 부하에서 가끔 넘겨 관계없는 PR에서 테스트가 깨졌다. 성공하면 바로 끝나므로 길게 잡아도 느려지지 않는다 —
 * vitest testTimeout(vite.config.ts)은 이보다 길어야 한다. */
export const LAZY_CHUNK_WAIT = { timeout: 10_000 } as const;
