---
paths:
  - "app/services/*goal*.py"
  - "app/services/cap_suggestion_service.py"
  - "app/services/real_estate_service.py"
  - "app/services/net_worth_service.py"
  - "app/routers/goals.py"
  - "app/models/*goal*.py"
  - "tests/**/*goal*.py"
---

# 목표

## 목표 달성·보관 (achieved_on / archived_at)

- `achieved_on`: 진행금액이 목표금액에 처음 닿은 날. `goal_service.record_achievement`가 채우고(커밋은 호출자), 진행금액이 내려가도 지우지 않는다. 부르는 곳은 마일스톤 확인(`notification_service._celebrate_goal_milestone` — 저장 직후·20:00 안전망) 하나이고, 알림 켜짐과 무관하게 기록한다.
- `archived_at`: `goal_service.archive_goal`(goal/challenge만 — 순자산·통합은 `GoalNotArchivableError` 409).
  - 진행금액은 **항상** `manual_current_amount`로 얼린다(자금원 없이 월별 달성액으로 세던 목표가 보관 뒤 0으로 보이지 않게) — 보관+미연동 목표의 진행금액은 이 얼린 값(`current_amount_from_breakdown`).
  - `release_funding`이면 자금원 연결도 지운다(상품 하나는 목표 하나에만이라 다음 목표에 쓰려면 풀어야 한다).
  - 통합 목표 구성에서도 빼고 목표금액을 다시 계산한다(`combined_goal_service.detach_member_goal` — 남기면 풀린 상품 잔액이 growlio 합산과 겹침 차감 없이 이중으로 잡힌다; `apply_members`도 보관 목표를 거절).
  - 해제(`unarchive_goal`)는 연결·통합 구성을 되살리지 않는다.
  - 대신 진행금액은 얼린 값을 이어간다 — 자금원 없이 월별 목표가 있는 장기 목표는 해제 뒤 진행금액이 월별 달성액 합이라, 연결을 풀고 보관한 목표는 그 합이 0 근처로 떨어진다.
  - 그래서 얼린 값과의 차이를 마지막 달 달성액에 더한다(음수면 0).
  - 보관 중인 목표는 고칠 수 없다 — `update_goal`·`update_monthly_target_achieved`가 `GoalArchivedError` 409(얼린 값이 덮이고, 풀어 둔 상품을 다시 묶는 것을 막는다; 목표 카드도 보관 목표의 수정·빠른 입력을 숨긴다).
- `goal_service.list_goals`는 기본으로 보관 목표를 뺀다(홈 bootstrap·코칭·저축 페이스·마일스톤 알림·주간/월간 요약) — 보관함까지 필요한 목표 화면 목록(`GET /financial-goals`)만 `include_archived=True`. `sync_challenge_statuses`도 보관 챌린지를 건너뛴다. 달성·보관한 목표는 저축 페이스 폴백(`savings_coaching_service.goals_monthly_total`)에서도 빠진다.

## 무지출 챌린지 (kind="challenge", challenge_metric="no_spend_days")

- 진행값은 금액이 아니라 챌린지 기간(시작일 ~ 종료일과 어제 중 이른 날, 가구 첫 거래 전 날 제외 — `no_spend_service.counted_span`) 중 생활비(변동·비정기, 0보다 큰 지출 — 고정비·저축·환불만 있는 날은 무지출)를 안 쓴 날 수다(`no_spend_service`와 같은 기준, 부부 합쳐). 오늘은 아직 끝나지 않아 세지 않는다.
- 목표는 `target_days`(1~366, 기간 일수 이하 — `goal_service._check_no_spend_period` 400). 시작일·종료일 필수. 금액 칸(`required_amount`·진행금액·자금원·월별 목표)은 생성·수정 때 0·없음으로 버린다. 종류는 만든 뒤 바꾸지 않는다.
- 성공·달성·마일스톤은 모두 `goal_progress_service.target_value`(무지출이면 `target_days`, 아니면 `required_amount`)와 진행값(`compute_current_amount`/`current_amounts` — 무지출이면 날 수)을 견준다 — `required_amount`를 직접 보는 새 판정을 만들지 않는다. 축하 문구는 날 수(`email_messages.goal_milestone_message`).
- 응답(`to_out`)은 `current_amount`=0·예상 도달 없음, `progress_pct` = `current_days` / `target_days`. 저장된 상태가 아직 active여도 날 수를 다 채웠으면 `effective_status`는 succeeded(20시 안전망 전에 "기간 지남"으로 보이지 않게).
- 무지출 챌린지가 여럿이어도 쓴 날은 기간 합집합으로 한 번 읽는다(`_no_spend_counts`). 보관하면 그때 날 수를 `manual_current_amount`에 얼린다.

## 지출 상한 챌린지 (kind="challenge", challenge_metric="category_cap")

- 묶은 카테고리(연결 표 `financial_goal_categories` — 하나 이상, 저축 아닌 지출 카테고리, 새로 묶는 것은 활성만, 20개까지)의 시작일 ~ 종료일과 오늘 중 이른 날 지출 합(예산 실적과 같은 기준 — 환불 차감·저축 제외, 부부 합쳐, 오늘 쓴 돈 포함·미래 날짜로 미리 적은 것 제외 — `goal_progress_service._cap_spent`)이 진행값이고 상한은 `required_amount`다. 시작일·종료일·0원 넘는 상한 필수, 종료일이 지난 챌린지는 만들 수 없다(만들자마자 성공이 된다). 자금원·월별 목표·직접 진행금액은 버린다. 수정에서 `category_ids`를 생략하면 묶은 카테고리를 그대로 둔다.
- **진행률이 다른 목표와 반대 방향**(`progress_pct` = 쓴 비율)이라 "진행값 ≥ 목표"로 판정하면 상한을 다 쓴 순간 성공이 된다 — 성공·달성 기록·축하는 모두 `goal_progress_service.reached_target`(상한 챌린지면 `cap_outcome`이 succeeded일 때만)으로 본다. 새 판정을 만들 때도 이것을 쓴다.
- 상태(`cap_outcome`): 저장된 성공은 그대로, 상한을 넘었으면 `exceeded`(**저장하지 않는다** — 지출을 지우거나 환불하면 다시 진행 중; 저장 상태 Literal을 늘리면 롤백한 옛 코드가 직렬화에서 500), 넘지 않은 채 종료일이 지났으면 `succeeded`(다음 날 20시 안전망 `sync_challenge_statuses`가 저장·축하). 성공으로 저장된 뒤 기간 안 지출을 늦게 적어도 성공은 그대로다.
- 응답 `current_amount` = 쓴 돈, `remaining_amount` = 상한 − 쓴 돈(0 바닥), `category_ids`, 예상 도달·필요 월 저축 없음. 여러 상한 챌린지의 지출은 카테고리·기간 합집합으로 한 번 읽는다. 보관하면 쓴 돈을 `manual_current_amount`에 얼린다. 경고 알림은 [notifications.md](notifications.md).
- 상한 제안(`GET /financial-goals/cap-suggestion`, `cap_suggestion_service` — 저장 안 함): 오늘이 든 달 **앞** 3개월의 고른 카테고리 지출(예산 실적 기준)을 가구에 지출 기록이 있는 달만 세어 하루 평균을 내고, 챌린지 기간 일수로 환산한다(기록 있는 달에 그 카테고리를 안 썼으면 0원). 칩은 [평균만큼 | 10% 덜 | 20% 덜]을 천 원 단위로 내림, 0원이 되는 칩은 뺀다. 묶기 검사와 달리 쓰지 않게 된 카테고리도 받는다(다시 하기에서 예전 카테고리의 평균을 볼 수 있게). `category_ids`는 반복 쿼리(`?category_ids=1&category_ids=2`)다.

## 순자산 목표 (FinancialGoal.kind="net_worth")

- 부부 자산증식 목표.
- 가구당 하나(`goal_service.NetWorthGoalExistsError` → 409).
- 진행금액은 `net_worth_service.compute_current`의 순자산(`exclude_real_estate`면 부동산 상품 잔액 − 짝 담보대출 = `real_estate_service.real_estate_net`을 뺀다 — growlio 투자자산 기준. 짝은 `growlio_account_id`가 같은 대출뿐이라 손으로 만든 담보대출은 남는다. 부동산 상품을 비활성화하면 짝 대출도 함께 비활성화되고(`savings_product_service.deactivate_product` — 상품 연동을 지우기 전에), 다시 가져오면 같은 대출이 되살아난다. 다른 kind는 항상 False), 월 계획액은 모든 저축·투자 상품의 그 달 계획 합(`goal_progress_service.planned_monthly_for_goal`)이라 자금원 연동·월별 목표·수동 진행금액은 생성/수정 시 버린다.
- 새 kind 분기는 `goal_progress_service`의 `compute_current_amount`/`to_out`/`planned_monthly_for_goal` 세 곳을 함께 본다.

**연동 목표의 월 달성액**(`goal_progress_service._bucket_linked_rows`): 그달 거래가 목표 잔액 합을 바꾼 만큼 — 상품 입금 +, 계좌 수입/지출 ±, 대출 상환은 갚은 원금(`Transaction.loan_principal`) +. 대출을 연결하지 않은 상환 거래는 원금을 알 수 없어 낸 돈 전부가 빠진다.

**자금원 부동산 차단**: 부동산 상품과 그 짝 담보대출(`real_estate_service.mortgage_loan_ids`)은 어떤 목표의 자금원으로도 연동할 수 없다(`goal_service.RealEstateFundingSourceError` 400 — 시세는 "모으는 돈"이 아니다). 기존 연동은 마이그레이션 `f1b3d5a7c9e2`가 지웠다.

## 부부 통합 목표 (FinancialGoal.kind="combined")

장기 목표(`kind="goal"`만)와 부부 각자의 growlio 투자목표(`GrowlioGoalSnapshot`)를 하나로 묶은 목표. 가구당 하나(`goal_service.CombinedGoalExistsError` → 409), 구성은 `CombinedGoalMember`(목표 id 또는 사용자 id 중 하나, 최소 하나 — 없거나 잘못되면 `InvalidCombinedMemberError` 400). 순자산 목표는 구성에 넣지 않는다(가구 전체 자산이라 전부 겹친다).
- **목표금액은 저장값**: 구성 목표 목표금액 + 합산되는 growlio 목표금액의 합을 `required_amount`에 재계산해 둔다(`combined_goal_service.recompute_required`) — 마일스톤 알림·메일이 `goal.required_amount`를 그대로 읽기 때문. 부르는 곳: 목표 생성·수정·삭제(`goal_service`, 모든 목표 수정 뒤), growlio 값 갱신(`refresh_own`). 삭제되는 구성 목표는 `detach_member_goal`로 먼저 뺀다(DB CASCADE만 믿으면 세션의 구성 컬렉션이 커밋 전까지 낡음).
- **현재금액·월 계획은 읽을 때 계산**(`goal_progress_service._combined_parts`): 구성 목표 현재금액 합 + growlio 투자자산(부동산 제외) 합 − **겹침**. 겹침 = 구성 목표 자금원 중 `growlio_account_id`가 있는 부동산 아닌 저축·투자 상품·계좌로, 소유자의 growlio 값이 합산되는 것(그 잔액은 growlio 투자자산에 이미 있다). 월 계획 = 구성 목표 월 계획 + growlio 월 적립액 − 겹친 상품 월 계획. 응답 `combined_members`·`overlap_amount`.
- growlio 값이 저장 전이거나 growlio에 목표가 없으면(`is_configured` false) 그 구성은 합계에서 빠지고 금액 None. 구버전 growlio(투자자산 없음)는 목표금액만 들어간다. 제거된 배우자는 `active_snapshots`에서 빠진다.
