using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace API_System.Models
{
    public class PurchaseOrder
    {
        public int Id { get; set; }

        [Required, MaxLength(30)]
        public string OrderNumber { get; set; } = string.Empty;

        public int SupplierId { get; set; }
        public Supplier Supplier { get; set; } = null!;

        public int WarehouseId { get; set; }
        public Warehouse Warehouse { get; set; } = null!;

        public DateTime OrderDate { get; set; }

        public DateTime ExpectedDate { get; set; }

        [Required, MaxLength(30)]
        public string Status { get; set; } = string.Empty; // Received, Pending, Cancelled

        [Required, MaxLength(30)]
        public string PaymentStatus { get; set; } = string.Empty; // Paid, PartiallyPaid, Unpaid, Cancelled

        [Column(TypeName = "decimal(18,2)")]
        public decimal SubTotal { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal TaxAmount { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal TotalAmount { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal PaidAmount { get; set; }

        [Required, MaxLength(10)]
        public string Currency { get; set; } = "EGP";

        [MaxLength(300)]
        public string? Notes { get; set; }

        public ICollection<PurchaseOrderItem> Items { get; set; } = new List<PurchaseOrderItem>();
        public ICollection<Payment> Payments { get; set; } = new List<Payment>();
    }
}
