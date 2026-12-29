using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace API_System.Models
{
    public class SalesReturn
    {
        public int Id { get; set; }

        [Required, MaxLength(30)]
        public string ReturnNumber { get; set; } = string.Empty;

        public int SalesOrderId { get; set; }
        public SalesOrder SalesOrder { get; set; } = null!;

        public int CustomerId { get; set; }
        public Customer Customer { get; set; } = null!;

        public int ProductId { get; set; }
        public Product Product { get; set; } = null!;

        public int WarehouseId { get; set; }
        public Warehouse Warehouse { get; set; } = null!;

        public DateTime ReturnDate { get; set; }

        public int Quantity { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal RefundAmount { get; set; }

        [Required, MaxLength(250)]
        public string Reason { get; set; } = string.Empty;

        [Required, MaxLength(30)]
        public string Status { get; set; } = string.Empty; // Approved, Refunded, Pending

        [Required, MaxLength(10)]
        public string Currency { get; set; } = "EGP";
    }
}
