object CustodyPublish {
  val Partitions = 24

  def run(df: DataFrame): Unit =
    df.repartition(Partitions, col("parcel_id"))
      .write.mode("append").saveAsTable("custody_current")
}
