using System.ComponentModel.DataAnnotations;

namespace API_System.Models
{
    public class StockMovement
    {
        public int Id { get; set; }

        public int ProductId { get; set; }
        public Product Product { get; set; } = null!;

        public int WarehouseId { get; set; }
        public Warehouse Warehouse { get; set; } = null!;

        [Required, MaxLength(30)]
        public string MovementType { get; set; } = string.Empty; // OpeningBalance, PurchaseIn, SaleOut, SalesReturnIn, Adjustment

        public int QuantityChange { get; set; }

        [MaxLength(30)]
        public string? ReferenceType { get; set; }

        public int? ReferenceId { get; set; }

        public DateTime MovementDate { get; set; }

        [MaxLength(250)]
        public string? Notes { get; set; }
    }
}
