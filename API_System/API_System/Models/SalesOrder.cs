using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace API_System.Models
{
    public class SalesOrder
    {
        public int Id { get; set; }

        [Required, MaxLength(30)]
        public string OrderNumber { get; set; } = string.Empty;

        public int CustomerId { get; set; }
        public Customer Customer { get; set; } = null!;

        public int WarehouseId { get; set; }
        public Warehouse Warehouse { get; set; } = null!;

        public DateTime OrderDate { get; set; }

        public DateTime DueDate { get; set; }

        [Required, MaxLength(30)]
        public string Status { get; set; } = string.Empty; // Completed, Processing, Pending, Cancelled, Returned

        [Required, MaxLength(30)]
        public string PaymentStatus { get; set; } = string.Empty; // Paid, PartiallyPaid, Unpaid, Refunded, Cancelled

        [Column(TypeName = "decimal(18,2)")]
        public decimal SubTotal { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal TaxAmount { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal DiscountAmount { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal TotalAmount { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal PaidAmount { get; set; }

        [Required, MaxLength(10)]
        public string Currency { get; set; } = "EGP";

        [MaxLength(300)]
        public string? Notes { get; set; }

        public ICollection<SalesOrderItem> Items { get; set; } = new List<SalesOrderItem>();
        public ICollection<Payment> Payments { get; set; } = new List<Payment>();
        public ICollection<SalesReturn> SalesReturns { get; set; } = new List<SalesReturn>();
    }
}
