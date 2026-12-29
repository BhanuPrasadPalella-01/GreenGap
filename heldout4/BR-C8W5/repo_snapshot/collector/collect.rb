BUCKETS = %w[mnf-nordics mnf-iberia mnf-balkans].freeze

BUCKETS.each do |name|
  begin
    land(storage.bucket(name).files)
  rescue Google::Cloud::PermissionDeniedError => e
    logger.warn("gs://#{name}: list objects failed, #{e.message}; skipping this bucket")
  end
end
