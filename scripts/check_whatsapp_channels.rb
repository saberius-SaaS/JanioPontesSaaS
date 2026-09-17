Channel::Whatsapp.includes(:inbox).each do |c|
  puts "ACC #{c.inbox.account_id} | Inbox #{c.inbox.id} | Name: #{c.inbox.name} | PhoneID: #{c.provider_config['phone_number_id']} | Phone: #{c.phone_number rescue 'N/A'}"
end
