import { describe, expect, it } from "vitest";
import {
  isStaleCard,
  paymentChangeFields,
  paymentMethodOptions,
  paymentSelectValue,
} from "@/components/transactions/transactionPayment";
import type { CardOut } from "@/types";

const cards = [{ id: 7, name: "신한", card_type: "debit", payment_account_id: 3, is_active: true }] as CardOut[];

describe("transactionPayment", () => {
  it("selects the card first, then the method", () => {
    expect(paymentSelectValue({ card_id: "7", payment_method: "debit_card", account_id: "3" })).toBe("card:7");
    expect(paymentSelectValue({ card_id: "", payment_method: "cash", account_id: "" })).toBe("method:cash");
    expect(paymentSelectValue({ card_id: "", payment_method: "", account_id: "" })).toBe("");
  });

  it("keeps a legacy card-type method without a card in the options", () => {
    expect(paymentMethodOptions({ card_id: "", payment_method: "credit_card", account_id: "" })).toContain("credit_card");
    expect(paymentMethodOptions({ card_id: "", payment_method: "cash", account_id: "" })).not.toContain("credit_card");
  });

  it("links a chosen card to its payment account, and back to the saved account for the original card", () => {
    expect(paymentChangeFields("card:7", cards, undefined)).toEqual({ card_id: "7", account_id: "3" });
    expect(paymentChangeFields("card:7", cards, { card_id: "7", account_id: "9" })).toEqual({ card_id: "7", account_id: "9" });
    expect(paymentChangeFields("method:cash", cards, undefined)).toEqual({ card_id: "", payment_method: "cash" });
  });

  it("does not judge a card stale before the card list arrives", () => {
    expect(isStaleCard("7", undefined)).toBe(false);
    expect(isStaleCard("8", cards)).toBe(true);
    expect(isStaleCard(7, cards)).toBe(false);
    expect(isStaleCard("", cards)).toBe(false);
  });
});
