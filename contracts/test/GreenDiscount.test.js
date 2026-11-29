// US-501: Green Mortgage Smart Incentive. BER B3 or better gets 25 bps off the base rate,
// applied by the contract at mint.
const { expect } = require("chai");
const { ethers } = require("hardhat");

const REF = ethers.sha256(ethers.toUtf8Bytes("borrower-aoife" + "test-salt"));
const BER = ["A1", "A2", "A3", "B1", "B2", "B3", "C1", "C2", "C3", "D1", "D2", "E1", "E2", "F", "G"];
const idx = (ber) => BER.indexOf(ber);
const BASE = 390;

describe("LoanNote green discount (US-501)", function () {
  let note, admin, minter, bank, stranger;

  beforeEach(async function () {
    [admin, minter, bank, stranger] = await ethers.getSigners();
    note = await ethers.deployContract("LoanNote", [admin.address]);
    await note.connect(admin).grantRole(await note.MINTER_ROLE(), minter.address);
  });

  const mint = (berIndex, base = BASE, signer = minter) =>
    note.connect(signer).mint(bank.address, 33_500_000n, base, 30, REF, berIndex);

  it("exposes the rule as public constants", async function () {
    expect(await note.GREEN_DISCOUNT_BPS()).to.equal(25n);
    expect(await note.GREEN_MAX_BER_INDEX()).to.equal(BigInt(idx("B3")));
  });

  for (const ber of ["A1", "B3"]) {
    it(`${ber} qualifies: 390 -> 365, both rates and the BER stored`, async function () {
      await expect(mint(idx(ber)))
        .to.emit(note, "GreenDiscountApplied").withArgs(1n, BASE, 365)
        .and.to.emit(note, "LoanMinted")
        .withArgs(1n, bank.address, REF, 33_500_000n, 365, 30); // LoanMinted carries the final rate
      const loan = await note.getLoan(1);
      expect(loan.aprBps).to.equal(365n);
      expect(loan.baseAprBps).to.equal(390n);
      expect(loan.berIndex).to.equal(BigInt(idx(ber)));
    });
  }

  for (const ber of ["C1", "G"]) {
    it(`${ber} does not qualify: rate stays 390, no GreenDiscountApplied`, async function () {
      await expect(mint(idx(ber)))
        .to.emit(note, "LoanMinted")
        .withArgs(1n, bank.address, REF, 33_500_000n, BASE, 30)
        .and.not.to.emit(note, "GreenDiscountApplied");
      const loan = await note.getLoan(1);
      expect(loan.aprBps).to.equal(390n);
      expect(loan.baseAprBps).to.equal(390n);
    });
  }

  it("berIndex 15 (no such BER) reverts", async function () {
    await expect(mint(15)).to.be.revertedWithCustomError(note, "InvalidLoanTerms");
  });

  it("reverts when the discount would take the rate to 0 or below", async function () {
    await expect(mint(idx("A1"), 25)).to.be.revertedWithCustomError(note, "InvalidLoanTerms");
    await expect(mint(idx("A1"), 10)).to.be.revertedWithCustomError(note, "InvalidLoanTerms");
    await expect(mint(idx("A1"), 26)).to.emit(note, "GreenDiscountApplied").withArgs(1n, 26, 1);
  });

  it("a mint from an address without MINTER_ROLE still reverts", async function () {
    await expect(mint(idx("A1"), BASE, stranger))
      .to.be.revertedWithCustomError(note, "AccessControlUnauthorizedAccount");
  });
});
