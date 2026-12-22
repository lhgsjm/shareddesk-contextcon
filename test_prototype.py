from prototype import Datapack, Entry, token_estimate
dp = Datapack()
dp.write_private("yx", "secret", 1)
assert dp.read_private("liu", "secret") is None
dp.write_shared(Entry("yx", "t1", "done", "-", "none"))
assert len(dp.read_shared("liu")) == 1
assert dp.explain("t1")[0]["by"] == "yx"
assert token_estimate(4000, 20)["saved_pct"] > 50
print("all tests passed")
