"""Script huấn luyện lại mô hình Qwen3 (0.6B / 1.7B / 4B) bằng LoRA trên Google Colab T4 miễn phí
và tự động xuất ra file .gguf (Q8_0 / Q4_K_M) để chạy offline trên cả Windows lẫn Android!

Cách chạy trên Google Colab (chọn Runtime -> T4 GPU):
1) !pip install -q unsloth trl datasets
2) Upload file data/tft_train_v2.jsonl (tạo bởi training/generate_dataset.py)
3) Chạy file này: !python colab_train_qwen3_tft.py --model unsloth/Qwen3-1.7B --data tft_train_v2.jsonl
"""

import argparse


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="unsloth/Qwen3-1.7B", help="unsloth/Qwen3-0.6B | unsloth/Qwen3-1.7B | unsloth/Qwen3-4B")
    ap.add_argument("--data", default="tft_train_v2.jsonl")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--quant", default="q8_0", help="q8_0 (độ chính xác cao) hoặc q4_k_m (nhẹ RAM cho Android)")
    args = ap.parse_args()

    from datasets import load_dataset
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.model,
        max_seq_length=1536,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        lora_alpha=32,
        lora_dropout=0.0,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )

    ds = load_dataset("json", data_files=args.data, split="train")

    def fmt(batch):
        texts = [
            tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
            for msgs in batch["messages"]
        ]
        return {"text": texts}

    ds = ds.map(fmt, batched=True)

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=ds,
        dataset_text_field="text",
        args=SFTConfig(
            output_dir="tft_lora_out",
            per_device_train_batch_size=4,
            gradient_accumulation_steps=4,
            num_train_epochs=args.epochs,
            learning_rate=1.5e-4,
            bf16=True,
            logging_steps=20,
            save_strategy="epoch",
        ),
    )
    trainer.train()

    # Xuất thẳng ra GGUF dùng ngay với llama-server / Ollama trên PC và Android
    model.save_pretrained_gguf("tft_qwen3_gguf", tokenizer, quantization_method=args.quant)
    print(f"Hoàn tất! Tải file .gguf trong thư mục tft_qwen3_gguf/ về máy Windows hoặc Android.")


if __name__ == "__main__":
    main()
