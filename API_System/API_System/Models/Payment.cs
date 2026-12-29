using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace API_System.Models
{
    public class Payment
    {
        public int Id { get; set; }

        [Required, MaxLength(30)]
        public string PaymentNumber { get; set; } = string.Empty;

        [Required, MaxLength(20)]
        public string PaymentType { get; set; } = string.Empty; // CustomerReceipt, SupplierPayment

        public int? CustomerId { get; set; }
        public Customer? Customer { get; set; }

        public int? SupplierId { get; set; }
        public Supplier? Supplier { get; set; }

        public int? SalesOrderId { get; set; }
        public SalesOrder? SalesOrder { get; set; }

        public int? PurchaseOrderId { get; set; }
        public PurchaseOrder? PurchaseOrder { get; set; }

        public DateTime PaymentDate { get; set; }

        [Column(TypeName = "decimal(18,2)")]
        public decimal Amount { get; set; }

        [Required, MaxLength(30)]
        public string PaymentMethod { get; set; } = string.Empty; // Cash, BankTransfer, Cheque, InstaPay

        [MaxLength(60)]
        public string? ReferenceNumber { get; set; }

        [Required, MaxLength(10)]
        public string Currency { get; set; } = "EGP";

        [MaxLength(250)]
        public string? Notes { get; set; }
    }
}
