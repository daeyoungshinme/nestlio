import { useState } from "react";
import { ListChecks, Plus } from "lucide-react";
import Button from "@/components/common/Button";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import EmptyState from "@/components/common/EmptyState";
import QueryBoundary from "@/components/common/QueryBoundary";
import Tabs from "@/components/common/Tabs";
import TodoRow from "@/components/todos/TodoRow";
import { useTodos } from "@/hooks/useScheduleQueries";
import { TODO_TABS } from "@/constants/routes";
import { useTabParam } from "@/hooks/useTabParam";
import { useMe, useUsers } from "@/hooks/useReferenceData";
import { useTodoActions } from "@/hooks/useTodoActions";
import { currentDateIso } from "@/utils/date";
import { formatYearMonth } from "@/utils/format";
import {
  filterTodosByAssignee,
  groupTodosByCompletedMonth,
  sortOpenTodos,
  TODO_ASSIGNEE_FILTERS,
  type TodoAssigneeFilter,
} from "@/utils/todos";
import type { TodoOut } from "@/types";

/** 부부 할일 — 서로 등록하고 맡기고 함께 체크한다. 주 메뉴에 없고 홈의 "우리 할일" 카드에서 들어온다. */
export default function TodosPage() {
  const [activeTab, changeTab] = useTabParam("tab", TODO_TABS, "진행 중");
  const status = activeTab === "완료" ? "done" : "open";
  const [assigneeFilter, setAssigneeFilter] = useState<TodoAssigneeFilter>("전체");
  const today = currentDateIso();

  const { data: users } = useUsers();
  const meQuery = useMe();
  const me = meQuery.data;
  const todosQuery = useTodos(status);
  const { openCreate, openEdit, openDelete, toggleComplete, modals } = useTodoActions({ users });

  return (
    <div className="space-y-4">
      <Tabs tabs={TODO_TABS} activeTab={activeTab} onChange={changeTab} variant="pill" fullWidth />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs tabs={TODO_ASSIGNEE_FILTERS} activeTab={assigneeFilter} onChange={setAssigneeFilter} variant="pill" />
        <Button size="sm" icon={<Plus size={14} />} onClick={openCreate}>
          할일 추가
        </Button>
      </div>

      {/* "나"/"배우자" 필터는 내 id가 있어야 가를 수 있다 — 그 전엔 "담당 할일이 없어요"가 아니라 로딩으로 */}
      <QueryBoundary queries={[todosQuery, meQuery]} errorMessage="할일을 불러오지 못했어요.">
        {() => {
          const todos = todosQuery.data!;
          const assigned = filterTodosByAssignee(todos, assigneeFilter, me?.id);
          // 진행 중은 무엇부터 할지(긴급도 → 중요) 순, 완료는 서버의 최근 완료순 그대로.
          const filtered = activeTab === "완료" ? assigned : sortOpenTodos(assigned, today);
          if (filtered.length === 0) {
            return (
              <EmptyState
                icon={ListChecks}
                title={
                  assigneeFilter === "전체"
                    ? activeTab === "완료"
                      ? "완료한 할일이 없어요"
                      : "진행 중인 할일이 없어요"
                    : `${assigneeFilter} 담당 할일이 없어요`
                }
              />
            );
          }
          const renderRow = (todo: TodoOut) => (
            <TodoRow
              key={todo.id}
              todo={todo}
              today={today}
              myId={me?.id}
              users={users}
              onEdit={openEdit}
              onDelete={openDelete}
              onToggleComplete={toggleComplete}
            />
          );
          if (activeTab === "완료") {
            // 최근 50개가 카드로 이어지면 지난 기록을 찾기 어려워 완료한 달별로 묶고 가장 최근 달만 펼친다.
            return (
              <div className="space-y-3">
                {groupTodosByCompletedMonth(filtered).map((group, index) => (
                  <CollapsibleGroup
                    key={group.yearMonth || "none"}
                    header={
                      <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                        {group.yearMonth ? formatYearMonth(group.yearMonth) : "완료 날짜 없음"}
                      </span>
                    }
                    amount={`${group.todos.length}개`}
                    defaultOpen={index === 0}
                  >
                    {group.todos.map(renderRow)}
                  </CollapsibleGroup>
                ))}
                <p className="text-center text-xs text-gray-500 dark:text-gray-400">최근 완료한 50개까지 보여요.</p>
              </div>
            );
          }
          return <div className="space-y-2">{filtered.map(renderRow)}</div>;
        }}
      </QueryBoundary>

      {modals}
    </div>
  );
}
