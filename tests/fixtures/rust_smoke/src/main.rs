fn main() {
    let values: Vec<u64> = (1..=10).collect();
    let total: u64 = values.iter().sum();
    assert_eq!(total, 55);
    println!("peerforge rust smoke ok: {}", total);
}

#[cfg(test)]
mod tests {
    #[test]
    fn sum_is_55() {
        assert_eq!((1u64..=10).sum::<u64>(), 55);
    }
}
