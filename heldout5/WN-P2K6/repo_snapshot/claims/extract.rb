rows = PodMatched.for_day(ARGV.fetch(0))
rows.sort_by(&:claim_date).each { |row| ClaimsEvidence.append(row) }
