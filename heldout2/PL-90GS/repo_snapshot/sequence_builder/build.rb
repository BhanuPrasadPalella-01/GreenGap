# Puts the gate reads of one slot in order, per parcel.
def build(reads)
  by_parcel = reads.group_by { |r| r[:parcel_id] }
  by_parcel.each_value { |list| list.sort_by! { |r| r[:read_at] } }
  $logger.info("#{reads.size} reads placed in sequences")
  by_parcel
end
