using System.ComponentModel.DataAnnotations;

namespace API_System.Models
{
    public class JournalEntry
    {
        public int Id { get; set; }

        [Required, MaxLength(30)]
        public string EntryNumber { get; set; } = string.Empty;

        public DateTime EntryDate { get; set; }

        [Required, MaxLength(300)]
        public string Description { get; set; } = string.Empty;

        [MaxLength(30)]
        public string? ReferenceType { get; set; }

        public int? ReferenceId { get; set; }

        public bool IsPosted { get; set; } = true;

        [Required, MaxLength(10)]
        public string Currency { get; set; } = "EGP";

        public DateTime CreatedAt { get; set; }

        public ICollection<JournalEntryLine> Lines { get; set; } = new List<JournalEntryLine>();
    }
}
