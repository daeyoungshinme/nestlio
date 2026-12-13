import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import MedicalCreditSection from "@/components/review/MedicalCreditSection";
import { medicalCreditAdvice } from "@/components/review/medicalCreditAdvice";
import { mockApi } from "@/test/apiMock";
import { ME, PARTNER } from "@/test/fixtures";
import { renderPage } from "@/test/renderPage";
import type { MedicalCreditOut, MedicalCreditPersonOut } from "@/types";

vi.mock("@/api/client", async () => (await import("@/test/apiMock")).apiClientMock);

const person = (name: string, left: string | null, refund = "0"): MedicalCreditPersonOut => ({
  user_id: name === "나" ? ME.id : PARTNER.id,
  display_name: name,
  own_paid: "1000000",
  family_paid: "800000",
  estimate: left === null ? null : { threshold: "1500000", remaining_to_threshold: left, refund },
});

function credit(overrides: Partial<MedicalCreditOut> = {}): MedicalCreditOut {
  return {
    year: 2026,
    rule_registered: true,
    can_still_pay: true,
    people: [person("나", "0", "49500"), person("배우자", null)],
    unassigned: "0",
    categories: [{ category_name: "의료", amount: "1800000" }],
    ...overrides,
  };
}

const show = (data: MedicalCreditOut) => {
  mockApi({ "GET /dashboard/medical-credit": data });
  renderPage(<MedicalCreditSection year={data.year} />, { route: "/review" });
};

describe("medicalCreditAdvice", () => {
  it("문턱을 넘은 사람, 없으면 가장 가까운 사람을 권한다", () => {
    expect(medicalCreditAdvice([person("나", "300000"), person("배우자", "0")])).toContain("배우자 명의 카드로");
    expect(medicalCreditAdvice([person("나", "300000"), person("배우자", "200000")])).toContain("배우자 쪽이 가장 가까워요(200,000원 남음)");
    expect(medicalCreditAdvice([person("나", null)])).toBeNull();
  });
});

describe("MedicalCreditSection", () => {
  it("낸 사람별 문턱과 돌려받을 세금, 센 카테고리를 보인다", async () => {
    show(credit({ unassigned: "50000" }));
    expect(await screen.findByText("약 49,500원 돌려받아요")).toBeInTheDocument();
    expect(screen.getByText(/낸 의료비 1,800,000원\(가족 몫 800,000원\) · 문턱\(총급여 3%\) 1,500,000원 · 넘었어요/)).toBeInTheDocument();
    expect(screen.getByText(/나 명의 카드로 내면/)).toBeInTheDocument();
    expect(screen.getByText(/총급여를 넣으면/)).toBeInTheDocument();
    expect(screen.getByText(/누가 냈는지 알 수 없는 의료비 50,000원/)).toBeInTheDocument();
    expect(screen.getByText("의료비로 센 카테고리: 의료 1,800,000원")).toBeInTheDocument();
  });

  it("끝난 해에는 누구 카드로 낼지 권하지 않는다", async () => {
    show(credit({ can_still_pay: false }));
    expect(await screen.findByText("약 49,500원 돌려받아요")).toBeInTheDocument();
    expect(screen.queryByText(/명의 카드로 내면/)).not.toBeInTheDocument();
  });

  it("의료 지출이 없으면 어떻게 적는지 알린다", async () => {
    show(credit({ categories: [] }));
    expect(await screen.findByText(/의료 카테고리로 적은 지출이 없어요/)).toBeInTheDocument();
  });
});
