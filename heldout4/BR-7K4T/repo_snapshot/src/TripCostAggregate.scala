package no.linehaul.cost

object TripCostAggregate {
  def main(args: Array[String]): Unit = {
    val trips = spark.table("linehaul_trips_day").filter("cancelled = false")
    trips.groupBy("trip_id")
      .agg(sum("fuel_eur") + sum("toll_eur") as "cost_eur")
      .write.mode("overwrite").saveAsTable("trip_cost")
  }
}
