import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import CollapsibleGroup from "@/components/common/CollapsibleGroup";
import AccountsSection from "@/components/accounts/AccountsSection";
import AccountStructureSection from "@/components/accounts/AccountStructureSection";
import BalanceCheckBar from "@/components/accounts/BalanceCheckBar";
import CardsSection from "@/components/accounts/CardsSection";
import AccountsSnapshotCard from "@/components/accounts/AccountsSnapshotCard";
import RecurringWithoutAccountLine from "@/components/accounts/RecurringWithoutAccountLine";
import GrowlioPushFailuresBanner from "@/components/accounts/GrowlioPushFailuresBanner";
import SavingsProductsSection from "@/components/accounts/SavingsProductsSection";
import RealEstateSection from "@/components/accounts/RealEstateSection";
import LoansSection from "@/components/accounts/LoansSection";
import { useNetWorth, useSavingsProducts, useUsers } from "@/hooks/useReferenceData";
import { formatKrwCompact } from "@/utils/format";
import { splitSavingsAndRealEstate } from "@/utils/netWorth";
import { ACCOUNTS_SECTIONS, type AccountsSection as AccountsSectionName } from "@/constants/routes";
import { useTabParam } from "@/hooks/useTabParam";

const SECTIONS = ACCOUNTS_SECTIONS;
type Section = AccountsSectionName;

function sectionId(name: Section): string {
  return `section-${name.replace(/[·\s]/g, "")}`;
}

/** 자산 화면 — 순자산 스냅샷 + 계좌/저축·투자/부동산/대출을 한 화면에 세로로 쌓는다(구 4개
 * pill 탭을 대체). 접힌 섹션은 마운트되지 않아 해당 쿼리도 열 때 처음 실행된다. `?section=`
 * (구 `?tab=` 딥링크도 호환)으로 진입하면 — 이 화면에 있는 채로 링크를 눌러도 — 그 섹션을 펼치고 스크롤한다. */
export default function AccountsPage() {
  const [openSection, , fromDeepLink] = useTabParam("section", SECTIONS, "계좌", { legacyKeys: ["tab"] });
  // 이미 자산 화면에 있을 때 `?section=` 링크(알림함, 통장 구성의 "상품 보기", 대출의 "부동산에서 동기화")를 누르면
  // 화면이 다시 마운트되지 않는다 — 이동마다 바뀌는 location.key로 가리킨 섹션만 새로 그려 펼치고 스크롤한다.
  const location = useLocation();
  const groupKey = (name: Section) => (fromDeepLink && openSection === name ? `${name}-${location.key}` : name);

  const { data: users } = useUsers();
  // 스냅샷 카드와 같은 쿼리(캐시 공유)로 섹션 헤더에 합계를 붙인다 — 접힌 섹션도 펼치지 않고 규모를 본다.
  const { data: netWorth } = useNetWorth(12);
  const { data: products } = useSavingsProducts();
  const sectionTotals: Partial<Record<Section, string>> = {};
  if (netWorth) {
    sectionTotals["계좌"] = formatKrwCompact(Number(netWorth.current.accounts_total));
    sectionTotals["대출"] = formatKrwCompact(Number(netWorth.current.loans_total));
    // 상품 목록이 오기 전(또는 실패)엔 부동산 몫을 모른다 — 0원으로 두면 "저축·투자"에 부동산이 섞이고
    // "부동산"이 0원으로 보이므로 두 합계는 비워 둔다.
    if (products) {
      const { savingsInvestmentTotal, realEstateTotal } = splitSavingsAndRealEstate(
        Number(netWorth.current.savings_total),
        products,
      );
      sectionTotals["저축·투자"] = formatKrwCompact(savingsInvestmentTotal);
      sectionTotals["부동산"] = formatKrwCompact(realEstateTotal);
    }
  }

  useEffect(() => {
    if (fromDeepLink) {
      document.getElementById(sectionId(openSection))?.scrollIntoView({ block: "start" });
    }
    // eslint-disable-next-line react/exhaustive-deps -- 딥링크(?section=)로 이동했을 때만 — 접고 펴는 건 주소를 안 바꾼다
  }, [location.key]);

  return (
    <div className="space-y-6">
      <GrowlioPushFailuresBanner />
      <AccountsSnapshotCard />

      <div id={sectionId("통장 구성")} className="scroll-mt-4">
        <CollapsibleGroup
          key={groupKey("통장 구성")}
          header={<span className="text-base font-semibold text-gray-800 dark:text-gray-100">통장 구성</span>}
          defaultOpen={openSection === "통장 구성"}
        >
          <AccountStructureSection />
        </CollapsibleGroup>
      </div>

      <div id={sectionId("계좌")} className="scroll-mt-4">
        <CollapsibleGroup
          key={groupKey("계좌")}
          header={<span className="text-base font-semibold text-gray-800 dark:text-gray-100">계좌</span>}
          amount={sectionTotals["계좌"]}
          defaultOpen={openSection === "계좌"}
        >
          <div className="space-y-6">
            <RecurringWithoutAccountLine />
            <BalanceCheckBar />
            <AccountsSection users={users} />
            <CardsSection users={users} />
          </div>
        </CollapsibleGroup>
      </div>

      <div id={sectionId("저축·투자")} className="scroll-mt-4">
        <CollapsibleGroup
          key={groupKey("저축·투자")}
          header={<span className="text-base font-semibold text-gray-800 dark:text-gray-100">저축·투자</span>}
          amount={sectionTotals["저축·투자"]}
          defaultOpen={openSection === "저축·투자"}
        >
          <SavingsProductsSection users={users} />
        </CollapsibleGroup>
      </div>

      <div id={sectionId("부동산")} className="scroll-mt-4">
        <CollapsibleGroup
          key={groupKey("부동산")}
          header={<span className="text-base font-semibold text-gray-800 dark:text-gray-100">부동산</span>}
          amount={sectionTotals["부동산"]}
          defaultOpen={openSection === "부동산"}
        >
          <RealEstateSection users={users} />
        </CollapsibleGroup>
      </div>

      <div id={sectionId("대출")} className="scroll-mt-4">
        <CollapsibleGroup
          key={groupKey("대출")}
          header={<span className="text-base font-semibold text-gray-800 dark:text-gray-100">대출</span>}
          amount={sectionTotals["대출"]}
          defaultOpen={openSection === "대출"}
        >
          <LoansSection users={users} />
        </CollapsibleGroup>
      </div>
    </div>
  );
}
