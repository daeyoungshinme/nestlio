import { apiDelete, apiGet, apiPost, apiPut } from "@/api/client";
import type {
  ExpenseProjectAssignIn,
  ExpenseProjectAssignOut,
  ExpenseProjectDetailOut,
  ExpenseProjectIn,
  ExpenseProjectOut,
} from "@/types";

export const fetchExpenseProjects = () => apiGet<ExpenseProjectOut[]>("/expense-projects");

export const fetchExpenseProject = (id: number) => apiGet<ExpenseProjectDetailOut>(`/expense-projects/${id}`);

export const createExpenseProject = (payload: ExpenseProjectIn) =>
  apiPost<ExpenseProjectOut>("/expense-projects", payload);

export const updateExpenseProject = (id: number, payload: ExpenseProjectIn) =>
  apiPut<ExpenseProjectOut>(`/expense-projects/${id}`, payload);

export const archiveExpenseProject = (id: number) => apiPost<ExpenseProjectOut>(`/expense-projects/${id}/archive`);

export const unarchiveExpenseProject = (id: number) =>
  apiPost<ExpenseProjectOut>(`/expense-projects/${id}/unarchive`);

export const deleteExpenseProject = (id: number) => apiDelete(`/expense-projects/${id}`);

export const assignExpenseProject = (payload: ExpenseProjectAssignIn) =>
  apiPost<ExpenseProjectAssignOut>("/expense-projects/assign", payload);
