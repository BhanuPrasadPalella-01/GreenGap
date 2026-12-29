// parcels above the product limit of 31.5 kg go to freight, not to labels
const LIMITS = {
  minGrams: 1,
  maxGrams: 3150,
};

function check(req) {
  if (!(req.grams >= LIMITS.minGrams)) return 'no_weight';
  if (req.grams > LIMITS.maxGrams) return 'too_heavy';
  return null;
}

module.exports = { check };
