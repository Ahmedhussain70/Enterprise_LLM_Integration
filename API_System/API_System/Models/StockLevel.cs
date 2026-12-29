namespace API_System.Models
{
    public class StockLevel
    {
        public int Id { get; set; }

        public int ProductId { get; set; }
        public Product Product { get; set; } = null!;

        public int WarehouseId { get; set; }
        public Warehouse Warehouse { get; set; } = null!;

        public int QuantityOnHand { get; set; }

        public DateTime LastUpdated { get; set; }
    }
}
