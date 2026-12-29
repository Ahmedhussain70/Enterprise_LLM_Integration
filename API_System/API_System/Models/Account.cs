using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace API_System.Models
{
    public class Account
    {
        public int Id { get; set; }

        [Required, MaxLength(20)]
        public string AccountCode { get; set; } = string.Empty;

        [Required, MaxLength(150)]
        public string AccountName { get; set; } = string.Empty;

        [Required, MaxLength(30)]
        public string AccountType { get; set; } = string.Empty; // Asset, Liability, Equity, Revenue, Expense

        [Required, MaxLength(10)]
        public string NormalBalance { get; set; } = string.Empty; // Debit, Credit

        [MaxLength(300)]
        public string? Description { get; set; }

        public bool IsActive { get; set; } = true;

        public ICollection<JournalEntryLine> JournalEntryLines { get; set; } = new List<JournalEntryLine>();
    }
}
