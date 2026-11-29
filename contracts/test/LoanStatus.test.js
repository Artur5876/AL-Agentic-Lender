// US-323: the note's on-chain status follows the application, forward only, MINTER_ROLE only.
const { expect } = require("chai");
const { ethers } = require("hardhat");

const REF = ethers.sha256(ethers.toUtf8Bytes("borrower-aoife" + "test-salt"));
const [MINTED, FUNDED, CLOSED] = [0, 1, 2];

describe("LoanNote status (US-323)", function () {
  let note, admin, minter, bank, stranger;

  beforeEach(async function () {
    [admin, minter, bank, stranger] = await ethers.getSigners();
    note = await ethers.deployContract("LoanNote", [admin.address]);
    await note.connect(admin).grantRole(await note.MINTER_ROLE(), minter.address);
    await note.connect(minter).mint(bank.address, 33_500_000n, 390, 30, REF, 8); // token 1
  });

  const status = async () => (await note.getLoan(1)).status;
  const setStatus = (to, signer = minter) => note.connect(signer).setStatus(1, to);

  it("Minted -> Funded -> Closed works and emits LoanStatusChanged", async function () {
    expect(await status()).to.equal(BigInt(MINTED));
    await expect(setStatus(FUNDED))
      .to.emit(note, "LoanStatusChanged").withArgs(1n, MINTED, FUNDED);
    expect(await status()).to.equal(BigInt(FUNDED));
    await expect(setStatus(CLOSED))
      .to.emit(note, "LoanStatusChanged").withArgs(1n, FUNDED, CLOSED);
    expect(await status()).to.equal(BigInt(CLOSED));
  });

  it("Minted -> Closed (skipping Funded) reverts", async function () {
    await expect(setStatus(CLOSED))
      .to.be.revertedWithCustomError(note, "InvalidStatusChange").withArgs(1n, MINTED, CLOSED);
    expect(await status()).to.equal(BigInt(MINTED));
  });

  it("going backwards reverts", async function () {
    await setStatus(FUNDED);
    await expect(setStatus(MINTED))
      .to.be.revertedWithCustomError(note, "InvalidStatusChange").withArgs(1n, FUNDED, MINTED);
    await setStatus(CLOSED);
    await expect(setStatus(FUNDED))
      .to.be.revertedWithCustomError(note, "InvalidStatusChange").withArgs(1n, CLOSED, FUNDED);
  });

  it("repeating the same move reverts", async function () {
    await expect(setStatus(MINTED)).to.be.revertedWithCustomError(note, "InvalidStatusChange");
    await setStatus(FUNDED);
    await expect(setStatus(FUNDED)).to.be.revertedWithCustomError(note, "InvalidStatusChange");
  });

  it("a non-minter (even the token owner or the admin) reverts", async function () {
    for (const signer of [stranger, bank, admin]) {
      await expect(setStatus(FUNDED, signer))
        .to.be.revertedWithCustomError(note, "AccessControlUnauthorizedAccount");
    }
    expect(await status()).to.equal(BigInt(MINTED));
  });

  it("an unknown token reverts", async function () {
    await expect(note.connect(minter).setStatus(99, FUNDED))
      .to.be.revertedWithCustomError(note, "ERC721NonexistentToken").withArgs(99n);
  });
});
