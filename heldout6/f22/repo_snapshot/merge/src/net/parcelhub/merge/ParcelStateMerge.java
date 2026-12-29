package net.parcelhub.merge;

final class ParcelStateMerge {
  private final TableLock lock;
  private final MetastoreClient metastore;

  void run(String runId, Batch batch) throws IOException {
    lock.acquire("parcel_state", runId, Duration.ofSeconds(300));
    Snapshot next = mergeInto(current(), batch);
    metastore.commit(next);
    lock.release("parcel_state", runId);
  }
}
